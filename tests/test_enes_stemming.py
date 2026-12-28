import unittest

from backend.eval.run_stemming import compare_stems, run_stemming, to_markdown

QUERIES = [{"qid": f"q{i:02}", "query": str(i), "type": "lexical"} for i in range(1, 11)]
QRELS = {q["qid"]: {"iyi": 2, "orta": 1, "kotu": 0} for q in QUERIES}


class FakeEngine:
    """Her sorguya aynı sıralamayı döndürür."""
    rrf_k, rerank_depth = 60, 30

    def __init__(self, *ranking):
        self.ranking = ranking

    def search(self, query, mode, k):
        return {"results": [{"doc_id": doc} for doc in self.ranking[:k]], "timings": {"total_ms": 1.0}}


class StemmingTests(unittest.TestCase):
    def setUp(self):
        engines = {"none": FakeEngine("kotu", "orta", "iyi"), "snowball": FakeEngine("iyi", "orta", "kotu"),
                   "prefix5": FakeEngine("iyi", "orta", "kotu")}
        self.per_query, self.summary = run_stemming(engines, QUERIES, QRELS)

    def value(self, metric, stem, threshold):
        return next(row[metric] for row in self.summary if row["query_group"] == "all" and row["mode"] == "bm25"
                    and (row["stem"], row["threshold"]) == (stem, threshold))

    def test_threshold_changes_mrr_but_not_ndcg(self):
        self.assertAlmostEqual(self.value("mrr", "none", 1), 1 / 2)
        self.assertAlmostEqual(self.value("mrr", "none", 2), 1 / 3)
        self.assertEqual(self.value("ndcg_at_10", "none", 1), self.value("ndcg_at_10", "none", 2))
        self.assertAlmostEqual(self.value("ndcg_at_10", "snowball", 1), 1)

    def test_every_stem_and_mode_is_measured_for_every_query(self):
        self.assertEqual(len(self.per_query), 2 * 2 * 3 * len(QUERIES))
        self.assertEqual(to_markdown(self.summary).count("\n"), 1 + 2 * 3)

    def test_pairs_are_compared_once_with_holm_correction(self):
        tests = compare_stems(self.per_query)
        self.assertEqual(len(tests), 6)
        same = next(t for t in tests if (t["mode"], t["a"], t["b"]) == ("bm25", "snowball", "prefix5"))
        self.assertEqual((same["changed_queries"], same["p_raw"], same["p_holm"]), (0, 1, 1))
        better = next(t for t in tests if (t["mode"], t["a"], t["b"]) == ("bm25", "none", "snowball"))
        self.assertEqual((better["n"], better["b_better"]), (10, 10))
        self.assertGreater(better["mean_b_minus_a"], 0)
        self.assertAlmostEqual(better["p_holm"], min(1, 6 * better["p_raw"]))


if __name__ == "__main__":
    unittest.main()
