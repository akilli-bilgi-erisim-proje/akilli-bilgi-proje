import unittest
from math import log2

from backend.eval.metrics import (
    evaluate_query, evaluate_run, ndcg_at_k, precision_at_k,
    recall_at_k, reciprocal_rank,
)


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.qrels = {"A": 2, "B": 1, "C": 0, "D": 2}
        self.ranking = ["C", "B", "A", "X"]

    def test_precision_and_recall(self):
        self.assertAlmostEqual(precision_at_k(self.ranking, self.qrels, 3), 2/3)
        self.assertAlmostEqual(recall_at_k(self.ranking, self.qrels, 3), 2/3)

    def test_short_ranking_precision_denominator(self):
        self.assertAlmostEqual(precision_at_k(["A"], self.qrels, 5), 1/5)

    def test_strict_binary_threshold(self):
        self.assertAlmostEqual(precision_at_k(self.ranking, self.qrels, 3, threshold=2), 1/3)
        self.assertAlmostEqual(recall_at_k(self.ranking, self.qrels, 3, threshold=2), 1/2)
        self.assertAlmostEqual(reciprocal_rank(self.ranking, self.qrels, threshold=2), 1/3)

    def test_graded_ndcg_by_hand(self):
        # Returned grades [0,1,2] versus ideal [2,2,1].
        observed = 1/log2(3) + 3/log2(4)
        ideal = 3/log2(2) + 3/log2(3) + 1/log2(4)
        self.assertAlmostEqual(ndcg_at_k(self.ranking, self.qrels, 3), observed/ideal)

    def test_ideal_ndcg(self):
        self.assertAlmostEqual(ndcg_at_k(["A", "D", "B"], self.qrels, 10), 1)

    def test_mrr_first_relevant_and_cutoff(self):
        self.assertEqual(reciprocal_rank(self.ranking, self.qrels), .5)
        self.assertEqual(reciprocal_rank(self.ranking, self.qrels, k=1), 0)

    def test_no_known_relevant_and_empty_results(self):
        for ranking, labels in (([], self.qrels), (["C", "X"], {"C": 0}), (["X"], {})):
            result = evaluate_query(ranking, labels)
            self.assertEqual((result.precision_at_k, result.recall_at_k, result.ndcg_at_10, result.mrr), (0, 0, 0, 0))

    def test_duplicate_ids_cannot_inflate_metrics(self):
        self.assertEqual(precision_at_k(["A", "A", "C"], self.qrels, 2), .5)
        self.assertAlmostEqual(recall_at_k(["A", "A", "C"], self.qrels, 2), 1/3)

    def test_ndcg_fixed_at_10(self):
        labels = {"X": 2}
        ranking = [str(i) for i in range(10)] + ["X"]
        result = evaluate_query(ranking, labels, k=15)
        self.assertEqual(result.ndcg_at_10, 0)
        self.assertEqual(result.recall_at_k, 1)
        self.assertAlmostEqual(result.mrr, 1/11)

    def test_macro_average_includes_missing_query(self):
        mean, by_query = evaluate_run({"q1": ["A"]}, {"q1": {"A": 2}, "q2": {"B": 2}}, k=1)
        self.assertEqual(set(by_query), {"q1", "q2"})
        self.assertEqual((mean.precision_at_k, mean.recall_at_k, mean.ndcg_at_10, mean.mrr), (.5, .5, .5, .5))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            ndcg_at_k(["A"], {"A": 3})
        with self.assertRaises(ValueError):
            precision_at_k(["A"], self.qrels, 0)
        with self.assertRaises(ValueError):
            reciprocal_rank(["A"], self.qrels, threshold=0)
        with self.assertRaises(ValueError):
            evaluate_run({"q1": ["A"]}, {})
        with self.assertRaises(ValueError):
            evaluate_run({"unknown": ["A"]}, {"q1": self.qrels})


if __name__ == "__main__":
    unittest.main()
