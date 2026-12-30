import tempfile
import unittest
from math import isnan
from pathlib import Path

from backend.eval.agreement import COMMON, analyze, cohen_kappa, confidence_interval, load_grades, to_markdown

A = [0, 0, 1, 1, 2, 2]
B = [0, 1, 1, 1, 2, 0]


def grades(*values):
    """q01 sorgusunun 1, 2, 3... numaralı ihalelerine sırayla verilen puanlar."""
    return {("q01", str(i)): value for i, value in enumerate(values, start=1)}


class KappaTests(unittest.TestCase):
    def test_matches_hand_calculation(self):
        # Aynı puan 4/6, şansla beklenen 1/3: (4/6 - 1/3) / (1 - 1/3) = 1/2.
        self.assertAlmostEqual(cohen_kappa(A, B), 1 / 2)
        # Farkların kareleri toplamı 5, şansla beklenen 7: 1 - 5/7 = 2/7.
        self.assertAlmostEqual(cohen_kappa(A, B, weighted=True), 2 / 7)

    def test_perfect_chance_opposite_and_undefined(self):
        self.assertEqual(cohen_kappa(A, A), 1)
        self.assertEqual(cohen_kappa([0, 0, 1, 1], [0, 1, 0, 1]), 0)
        self.assertEqual(cohen_kappa([0, 0, 2, 2], [2, 2, 0, 0], weighted=True), -1)
        self.assertTrue(isnan(cohen_kappa([1, 1], [1, 1])))
        self.assertTrue(all(map(isnan, confidence_interval([1, 1], [1, 1]))))

    def test_confidence_interval_is_repeatable_and_surrounds_kappa(self):
        a, b = A * 10, B * 10
        low, high = confidence_interval(a, b)
        self.assertEqual((low, high), confidence_interval(a, b))
        self.assertTrue(low < cohen_kappa(a, b, weighted=True) < high)


class FileTests(unittest.TestCase):
    def load(self, text, name="efe.csv"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.write_text(text, encoding="utf-8")
            return load_grades(path)

    def test_reads_excel_csv_plain_csv_and_llm_json(self):
        expected = {("q01", "6177"): 2, ("q02", "6492"): 0}
        self.assertEqual(self.load("\ufeffqid;doc_id;title;grade\nq01;6177;SEBZE;2\nq02;6492;SAYAÇ; 0\n;;;\n"), expected)
        self.assertEqual(self.load("qid,doc_id,grade\nq01,6177,2\nq02,6492,0\n"), expected)
        self.assertEqual(self.load('{"q01": {"6177": 2}, "q02": {"6492": 0}}', "qrels.json"), expected)

    def test_bad_files_are_rejected(self):
        header = "qid,doc_id,grade\n"
        for text, message in ((header + "q01,1,\n", "0, 1 veya 2"), (header + "q01,1,3\n", "0, 1 veya 2"),
                              (header + "q01,1,2\nq01,1,2\n", "iki kez"), (header, "hiç puan yok"),
                              ("qid,doc_id\nq01,1\n", "sütunları gerekli")):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                self.load(text)


class AnalysisTests(unittest.TestCase):
    def test_llm_is_compared_with_the_median_of_the_humans(self):
        humans = {"efe": grades(0, 0, 2), "enes": grades(0, 1, 2), "hikmet": grades(1, 2, 2)}
        result = analyze({**grades(0, 1, 1), ("q09", "7"): 2}, humans)
        rows = result["comparisons"]
        self.assertEqual([(row["a"], row["b"]) for row in rows],
                         [("LLM", COMMON), ("LLM", "efe"), ("LLM", "enes"), ("LLM", "hikmet"),
                          ("efe", "enes"), ("efe", "hikmet"), ("enes", "hikmet")])
        self.assertEqual({row["pairs"] for row in rows}, {3})
        self.assertAlmostEqual(rows[0]["same_grade"], 2 / 3)
        self.assertEqual(result["confusion"], [[1, 0, 0], [0, 1, 0], [0, 1, 0]])
        self.assertEqual(list(result["confusion_by_member"]), ["efe", "enes", "hikmet"])
        self.assertEqual(result["confusion_by_member"]["efe"], [[1, 1, 0], [0, 0, 0], [0, 1, 0]])
        self.assertIn("| LLM – ortak insan puanı | 3 | %67 |", to_markdown(result))

    def test_all_raters_must_grade_the_same_pairs(self):
        with self.assertRaisesRegex(ValueError, "enes"):
            analyze(grades(0, 1), {"efe": grades(0, 1), "enes": grades(0)})
        with self.assertRaisesRegex(ValueError, "LLM"):
            analyze(grades(0), {"efe": grades(0, 1), "enes": grades(0, 1)})


if __name__ == "__main__":
    unittest.main()
