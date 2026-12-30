import unittest
from math import log2
from unittest.mock import patch

from backend.eval.run_casing import EXAMPLES, dense_ranks, docs_to_rank, is_uppercase, make_engines, measure, to_markdown
from backend.retrieval.engine import FIELDS, Corpus, SearchEngine

QUERIES = [{"qid": "q01", "query": "ışık", "type": "lexical"}]


def corpus(**titles):
    """Başlıkları verilen ihaleler; her ihalenin tek parçası vardır ve metni başlığıdır."""
    return Corpus([{**dict.fromkeys(FIELDS, ""), "doc_id": doc_id, "title": title} for doc_id, title in titles.items()],
                  [{"chunk_id": f"{doc_id}-0", "doc_id": doc_id, "text": title} for doc_id, title in titles.items()])


class FakeRetriever:
    """Arama yerine ihaleleri verilen sırayla döndürür."""
    model_name, revision, encoder = "e5", "r1", object()

    def __init__(self, *order):
        self.order = order

    def search(self, query, k):
        return [(f"{doc_id}-0", -float(rank)) for rank, doc_id in enumerate(self.order[:k])]


class FakeReranker:
    """Sırayı değiştirmez, okuduğu metinleri kaydeder."""

    def __init__(self):
        self.read = []

    def score(self, query, passages):
        self.read.append(passages)
        return [0.0] * len(passages)


class CasingTests(unittest.TestCase):
    def setUp(self):
        self.corpus = corpus(a="IŞIK İLANI", b="Su Sayacı")
        self.dense, self.lower_dense, self.reranker = FakeRetriever("b", "a"), FakeRetriever("a", "b"), FakeReranker()
        with patch("backend.eval.run_casing.DenseRetriever.build", return_value=self.lower_dense) as self.build:
            self.engines = make_engines(self.corpus, FakeRetriever("a"), self.dense, self.reranker)

    def test_uppercase_titles(self):
        for title, expected in (("KESİNTİSİZ GÜÇ KAYNAĞI ALIMI", True), ("2025 YILI 3 KALEM ILIK ASFALT", True),
                                ("KGK Cihazları İçin Akü Alımı", False), ("kesintisiz güç kaynağı", False), ("2025/14", False)):
            with self.subTest(title=title):
                self.assertEqual(is_uppercase(title), expected)

    def test_lowercase_index_uses_turkish_letters_and_the_same_model(self):
        (chunk_ids, texts), options = self.build.call_args
        self.assertEqual((chunk_ids, texts), (["a-0", "b-0"], ["ışık ilanı", "su sayacı"]))
        self.assertEqual(options, {"model_name": "e5", "revision": "r1", "encoder": self.dense.encoder})
        self.assertEqual(self.corpus.texts, ["IŞIK İLANI", "Su Sayacı"])  # asıl metinler değişmez

    def test_each_setting_changes_only_what_it_says(self):
        for text, order, read in (("original", ["b", "a"], "IŞIK İLANI"), ("e5_lower", ["a", "b"], "IŞIK İLANI"),
                                  ("both_lower", None, "ışık ilanı")):
            with self.subTest(text=text):
                if order:
                    found = self.engines[text, "dense"].search("ışık", "dense", 10)["results"]
                    self.assertEqual([row["doc_id"] for row in found], order)
                self.engines[text, "hybrid_rerank"].search("ışık", "hybrid_rerank", 10)
                self.assertIn(read, self.reranker.read[-1])

    def test_unjudged_results_are_counted_and_score_zero(self):
        engines = {key: self.engines[key] for key in (("original", "dense"), ("e5_lower", "dense"))}
        original, lower = measure(engines, QUERIES, {"q01": {"a": 2}})  # "b" puansız
        # İlgili ihale ikinci sırada: 3 / log2(3), ideal sıralamada 3.
        self.assertAlmostEqual(original["ndcg_at_10"], 1 / log2(3))
        self.assertEqual(lower["ndcg_at_10"], 1)
        self.assertEqual([(row["unjudged"], row["returned"]) for row in (original, lower)], [(1, 2), (1, 2)])

    def test_rank_is_found_beyond_the_search_depth(self):
        ids = [f"d{number}" for number in range(300)]
        engine = SearchEngine(corpus(**dict.fromkeys(ids, "metin")), FakeRetriever(), FakeRetriever(*ids), FakeReranker())
        self.assertGreater(300, engine.candidate_depth)
        self.assertEqual(dense_ranks(engine, "ışık", ["d0", "d299"]), {"d0": 1, "d299": 300})

    def test_every_target_is_ranked(self):
        queries = {"q01": {"qid": "q01"}, "q12": {"qid": "q12", "target_doc_id": "1360"}, "q30": {"qid": "q30", "target_doc_id": "1880"}}
        self.assertEqual(docs_to_rank(queries), {"q12": ["1360"], "q30": EXAMPLES["q30"]})
        self.assertIn("1880", EXAMPLES["q30"])

    def test_table_shows_scores_and_ranks(self):
        table = to_markdown({"results": [{"text": "e5_lower", "mode": "dense", "ndcg_at_10": 0.5, "unjudged": 3, "returned": 20}],
                             "dense_ranks": {"q30": {"original": {"57": 345}, "e5_lower": {"57": 22}}}})
        self.assertIn("| E5'e küçük harfle | dense | 0.500 | 3/20 |", table)
        self.assertIn("| q30 | 57 | 345 | 22 |", table)


if __name__ == "__main__":
    unittest.main()
