import contextlib
import csv
import io
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import httpx

from backend.eval.labeling import CachedReranker, build_pool, choose_pairs, judge_all, read_queries, write_sheet

DOC = {"title": "SEBZE; MEYVE ALIMI", "institution": "İzmir Büyükşehir Belediyesi", "tender_type": "MAL ALIMLARI",
       "procedure": "Açık", "tender_date": ""}


class FakeEngine:
    def __init__(self, *doc_ids):
        self.doc_ids = doc_ids

    def search(self, query, mode, k):
        return {"results": [{"doc_id": doc_id} for doc_id in self.doc_ids[:k]]}


class PoolTests(unittest.TestCase):
    def test_pool_is_the_union_of_all_runs_without_rank_information(self):
        runs = [(FakeEngine("30", "4", "5"), "bm25", 2), (FakeEngine("4", "100"), "dense", 2)]
        self.assertEqual(build_pool([{"qid": "q01", "query": "sebze"}], runs), {"q01": ["4", "30", "100"]})

    def test_cached_reranker_scores_each_pair_once(self):
        calls = []

        class Reranker:
            def score(self, query, passages):
                calls.append(passages)
                return [float(len(p)) for p in passages]

        reranker = CachedReranker(Reranker())
        self.assertEqual(reranker.score("q", ["a", "bb"]), [1, 2])
        self.assertEqual(reranker.score("q", ["bb", "ccc", "a"]), [2, 3, 1])
        self.assertEqual(calls, [["a", "bb"], ["ccc"]])

    def test_repeated_or_empty_queries_are_rejected(self):
        for rows in ([{"qid": "q01", "query": "a"}] * 2, [{"qid": "q01", "query": " "}], []):
            with self.subTest(rows=rows), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "queries.jsonl"
                path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_queries(path)


class JudgeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "judgments.jsonl"
        self.requests = []

    def judge(self, *answers, query="sebze", pool=None):
        answers = list(answers)

        def handler(request):
            self.requests.append(json.loads(request.content))
            return httpx.Response(200, json={"message": {"content": answers.pop(0)}})
        client = httpx.Client(transport=httpx.MockTransport(handler))
        with contextlib.redirect_stdout(io.StringIO()):
            return judge_all(client, {"q01": {"query": query}}, {"1": DOC, "2": DOC},
                             pool or {"q01": ["1", "2"]}, self.log, "gemma3:12b")

    def test_resumes_after_failure_and_judges_again_when_the_query_changes(self):
        good, bad = '{"gerekce": "x", "puan": 2}', '{"gerekce": "x", "puan": 7}'
        with self.assertRaisesRegex(RuntimeError, "q01/2"):
            self.judge(good, bad)
        self.assertEqual(self.judge(good), {"q01": {"1": 2, "2": 2}})
        self.assertEqual(self.judge(), {"q01": {"1": 2, "2": 2}})
        self.assertEqual(len(self.requests), 3)
        self.judge(good, good, query="meyve")
        self.assertEqual(len(self.requests), 5)

    def test_unreachable_model_stops_immediately(self):
        client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(404)))
        with self.assertRaises(httpx.HTTPStatusError), contextlib.redirect_stdout(io.StringIO()):
            judge_all(client, {"q01": {"query": "a"}}, {"1": DOC}, {"q01": ["1"]}, self.log, "yok")


class SheetTests(unittest.TestCase):
    def test_sample_is_balanced_repeatable_and_filled_when_a_grade_is_rare(self):
        qrels = {f"q{q:02}": {str(d): 0 if d < 8 else 1 if d < 10 or q > 5 else 2 for d in range(12)} for q in range(1, 31)}
        pairs = choose_pairs(qrels)
        self.assertEqual((len(pairs), len(set(pairs))), (99, 99))
        self.assertEqual(pairs, choose_pairs(qrels))
        counts = Counter(qrels[qid][doc_id] for qid, doc_id in pairs)
        self.assertEqual(counts[2], 10)
        self.assertTrue(counts[0] >= 33 and counts[1] >= 33)
        with self.assertRaises(ValueError):
            choose_pairs({"q01": {"1": 0}})

    def test_sheet_is_blind_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "enes.csv"
            write_sheet(path, [("q01", "1")], {"q01": {"query": "sebze"}}, {"1": DOC})
            with path.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file, delimiter=";"))
            self.assertEqual((rows[0]["qid"], rows[0]["doc_id"], rows[0]["baslik"], rows[0]["grade"]),
                             ("q01", "1", DOC["title"], ""))
            with self.assertRaises(FileExistsError):
                write_sheet(path, [], {}, {})


if __name__ == "__main__":
    unittest.main()
