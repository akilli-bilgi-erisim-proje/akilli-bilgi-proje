import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import httpx

from backend import config
from backend.api.main import MAX_SOURCES
from backend.eval.labeling import read_jsonl
from backend.eval.rag_experiment import WARM_UP, grade, run, to_markdown
from backend.rag.generator import NO_ANSWER

QUESTIONS = config.DATA / "qrels" / "rag_questions.jsonl"
SOURCES = [{"doc_id": doc_id, "title": f"İLAN {doc_id}", "institution": "Kurum", "procedure": "Açık",
            "tender_date": "01.01.2025 10:00", "ikn": "", "passage": "metin"} for doc_id in ("10", "20", "30")]


class FakeEngine:
    """Gerçek modeller yerine her soruda aynı üç ihaleyi döndürür."""

    def search(self, query, mode, k):
        return {"results": SOURCES[:k]}


def answered(qid, kind, doc_ids, cited, correct, supported, answer="cevap [1]", seconds=10.0):
    return {"qid": qid, "type": kind, "question": f"{qid} sorusu?", "expected": "beklenen", "doc_ids": doc_ids, "answer": answer,
            "sources": SOURCES, "cited": cited, "seconds": seconds, "correct": correct, "supported": supported}


class QuestionFileTests(unittest.TestCase):
    def test_expected_answers_match_the_tender_records(self):
        questions = read_jsonl(QUESTIONS)
        docs = {doc["doc_id"]: doc for doc in read_jsonl(config.DATA / "processed" / "docs.jsonl")}
        self.assertEqual([q["qid"] for q in questions], [f"r{number:02}" for number in range(1, 21)])
        self.assertEqual(len({q["question"] for q in questions}), 20)
        self.assertEqual(Counter(q["type"] for q in questions), {"single": 8, "multiple": 4, "paraphrase": 4, "unanswerable": 4})
        for question in questions:
            with self.subTest(qid=question["qid"]):
                if question["type"] == "unanswerable":
                    self.assertEqual((question["expected"], question["doc_ids"]), (NO_ANSWER, []))
                    continue
                self.assertIn(len(question["doc_ids"]), range(1, MAX_SOURCES + 1))
                for doc_id in question["doc_ids"]:
                    doc = docs[doc_id]
                    facts = (doc["tender_date"][:10], doc["ikn"], doc["procedure"], doc["institution"].split("Belediyesi ")[-1])
                    self.assertTrue(any(fact and fact in question["expected"] for fact in facts), doc_id)


class RunTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.questions, self.output = Path(folder.name) / "questions.jsonl", Path(folder.name) / "answers.json"
        self.questions.write_text('{"qid": "r01", "type": "single", "question": "Ne?", "expected": "x", "doc_ids": ["20"]}\n', encoding="utf-8")

    def run_with(self, model):
        with (patch("backend.api.main.SearchEngine.from_indexes", return_value=FakeEngine()), redirect_stdout(StringIO()),
              patch("backend.api.main.stream_answer", model), patch("backend.eval.rag_experiment.model_digest", return_value="abc")):
            run(self.questions, self.output)

    def test_answers_are_saved_with_sources_and_never_overwritten(self):
        asked = []
        self.run_with(lambda question, sources: asked.append(question) or iter(["Tarih\n", "01.01.2025 [2]"]))
        self.assertEqual(asked, [WARM_UP, "Ne?"])  # ısınma sorusu sorulur ama kaydedilmez
        saved = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(saved["settings"]["model_digest"], "abc")
        [row] = saved["rows"]
        self.assertEqual((row["qid"], row["answer"], row["cited"], row["correct"]), ("r01", "Tarih\n01.01.2025 [2]", ["20"], None))
        self.assertEqual([source["doc_id"] for source in row["sources"]], ["10", "20", "30"])
        with self.assertRaisesRegex(SystemExit, "zaten var"):
            self.run_with(lambda question, sources: iter(["yeni cevap"]))
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8")), saved)

    def test_model_failure_stops_without_saving(self):
        def broken(question, sources):
            raise httpx.ConnectError("bağlantı yok")
            yield

        with self.assertLogs("backend.api.main", "ERROR"), self.assertRaisesRegex(SystemExit, "Ollama"):
            self.run_with(broken)
        self.assertFalse(self.output.exists())


class GradeTests(unittest.TestCase):
    def test_grades_are_checked_and_grading_can_be_continued(self):
        rows = [answered("r01", "single", ["10"], ["10"], None, None),
                answered("r02", "unanswerable", [], [], None, None, answer=NO_ANSWER),
                answered("r03", "single", ["20"], ["10"], None, None)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "answers.json"
            path.write_text(json.dumps({"rows": rows}), encoding="utf-8")

            def grade_with(*typed, qid=None):
                with patch("builtins.input", side_effect=typed), redirect_stdout(StringIO()):
                    grade(path, qid)
                return self.read(path)

            # Boş ve geçersiz puan yeniden sorulur; "bilgi yok" cevabında kaynak sorulmaz; üçüncü soruda yarıda kesilir.
            with self.assertRaises(KeyboardInterrupt):
                grade_with("", "3", "2", "2", "1", "2", KeyboardInterrupt)
            self.assertEqual(self.read(path), [(2, 1), (2, None), (None, None)])
            self.assertEqual(grade_with("0", "0"), [(2, 1), (2, None), (0, 0)])
            self.assertEqual(grade_with("1", "1", qid="r01"), [(1, 1), (2, None), (0, 0)])

    def read(self, path):
        return [(row["correct"], row["supported"]) for row in json.loads(path.read_text(encoding="utf-8"))["rows"]]


class SummaryTests(unittest.TestCase):
    def test_table_matches_hand_calculation(self):
        table = to_markdown([
            answered("r01", "single", ["10"], ["10"], 2, 1, seconds=10),
            answered("r02", "single", ["99"], ["20"], 0, 0, seconds=20),  # doğru ihale aramada bulunamamış
            answered("r03", "multiple", ["10", "20", "30"], ["10", "30"], 1, 1, seconds=30),
            answered("r04", "unanswerable", [], [], 2, None, answer=NO_ANSWER, seconds=4),
        ])
        self.assertIn("| Tek ihale | 2 | 1 | 0 | 1 | 1/2 | 1/2 | 1/2 | 15.0 |", table)
        self.assertIn("| Birden çok ihale | 1 | 0 | 1 | 0 | 1/1 | 3/3 | 2/3 | 30.0 |", table)
        self.assertIn("| Cevabı veride yok | 1 | 1 | 0 | 0 | - | - | - | 4.0 |", table)
        self.assertIn("| Toplam | 4 | 2 | 1 | 1 | 2/3 | 4/5 | 3/5 | 16.0 |", table)
        self.assertNotIn("Farklı kelimelerle", table)
        self.assertIn("Tam doğru: 2/4, %95 güven aralığı (Wilson): %15 – %85", table)
        self.assertEqual([line[2:5] for line in table.splitlines() if line.startswith("- ")], ["r02", "r03"])

    def test_ungraded_answers_are_rejected(self):
        with self.assertRaisesRegex(SystemExit, "r07"):
            to_markdown([answered("r07", "single", ["10"], ["10"], None, None)])


if __name__ == "__main__":
    unittest.main()
