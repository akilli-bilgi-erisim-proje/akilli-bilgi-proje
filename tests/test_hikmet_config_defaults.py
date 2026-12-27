import inspect
import unittest

from backend import config
from backend.retrieval import dense, engine, fusion, rerank
from backend.eval.run_experiments import make_variants


class SharedConfigDefaultsTest(unittest.TestCase):
    def test_model_and_retrieval_defaults_match_shared_config(self):
        self.assertEqual(dense.DEFAULT_MODEL, config.EMBED_MODEL)
        self.assertEqual(rerank.DEFAULT_MODEL, config.RERANK_MODEL)
        params = inspect.signature(engine.SearchEngine).parameters
        self.assertEqual(params['candidate_depth'].default, config.CHUNK_DEPTH)
        self.assertEqual(params['rrf_k'].default, config.RRF_K)
        self.assertEqual(params['rerank_depth'].default, config.RERANK_DEPTH)
        self.assertEqual(inspect.signature(fusion.reciprocal_rank_fusion).parameters['k'].default, config.RRF_K)
        baseline = make_variants()[0]
        self.assertEqual((baseline.rrf_k, baseline.rerank_depth), (config.RRF_K, config.RERANK_DEPTH))


if __name__ == '__main__':
    unittest.main()
