import unittest

from backend.retrieval.fusion import reciprocal_rank_fusion


class FusionTests(unittest.TestCase):
    def test_rank_sum_and_overlap(self):
        # k=1: B gets 1/3 + 1/2; A gets only 1/2; C gets only 1/3.
        result = reciprocal_rank_fusion(
            {"bm25": ["A", "B"], "dense": ["B", "C"]}, k=1
        )
        self.assertEqual([h.doc_id for h in result], ["B", "A", "C"])
        self.assertAlmostEqual(result[0].score, 5/6)
        self.assertEqual(result[0].ranks, {"bm25": 2, "dense": 1})

    def test_cutoff_after_fusion(self):
        rankings = {"bm25": ["A", "X"], "dense": ["B", "X"]}
        self.assertEqual(reciprocal_rank_fusion(rankings, top_k=1)[0].doc_id, "X")

    def test_duplicate_ids_do_not_inflate_score(self):
        result = reciprocal_rank_fusion({"bm25": ["a", "a", "b"]}, k=0)
        self.assertEqual([(h.doc_id, h.score) for h in result], [("a", 1), ("b", .5)])

    def test_stable_ties_and_input_order(self):
        a = reciprocal_rank_fusion({"dense": ["z"], "bm25": ["a"]})
        b = reciprocal_rank_fusion({"bm25": ["a"], "dense": ["z"]})
        self.assertEqual(a, b)
        self.assertEqual([h.doc_id for h in a], ["a", "z"])

    def test_empty_results(self):
        self.assertEqual(reciprocal_rank_fusion({}), [])
        self.assertEqual(reciprocal_rank_fusion({"bm25": [], "dense": []}), [])
        self.assertEqual(reciprocal_rank_fusion({"bm25": ["A"]}, top_k=0), [])

    def test_single_method_preserves_order(self):
        self.assertEqual(
            [h.doc_id for h in reciprocal_rank_fusion({"dense": ["z", "a", "t"]})],
            ["z", "a", "t"],
        )

    def test_invalid_configuration(self):
        for kwargs in ({"k": -1}, {"k": True}, {"k": 1.5}, {"top_k": -1}, {"top_k": False}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                reciprocal_rank_fusion({"bm25": ["A"]}, **kwargs)
        for rankings in ({"": ["A"]}, {"bm25": [""]}, {"bm25": "A"}):
            with self.subTest(rankings=rankings), self.assertRaises(ValueError):
                reciprocal_rank_fusion(rankings)


if __name__ == "__main__":
    unittest.main()
