from io import BytesIO
import json
import sys
from types import SimpleNamespace
from unittest.mock import patch, Mock
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
import numpy as np

from backend.retrieval.dense import DenseRetriever, corpus_fingerprint, _dependencies
from backend.retrieval.rerank import CrossEncoderReranker
from backend.retrieval.engine import Corpus, SearchEngine, MODES, FIELDS


class FakeEncoder:
    """Fixed test vectors, NOT model-generated embeddings."""
    def __init__(self):
        self.calls = []

    def encode(self, inputs, **kwargs):
        self.calls.extend(inputs)
        return [[1, 0] if "fuel" in text else [0, 2] for text in inputs]


class FakeIndex:
    """Exact NumPy stand-in to check adapter wiring without FAISS runtime."""
    def __init__(self, n):
        self.d = n
        self.vectors = np.empty((0, n), dtype=np.float32)

    @property
    def ntotal(self):
        return len(self.vectors)

    def add(self, vectors):
        self.vectors = np.concatenate([self.vectors, vectors])

    def search(self, queries, k):
        scores = queries @ self.vectors.T
        order = np.argsort(-scores, axis=1, kind="stable")[:, :k]
        return np.take_along_axis(scores, order, axis=1), order


class FakeFaiss:
    IndexFlatIP = FakeIndex

    # No write_index/read_index: they fail on non-ASCII Windows paths, so they must not be used.
    @staticmethod
    def serialize_index(index):
        buffer = BytesIO()
        np.save(buffer, index.vectors, allow_pickle=False)
        return np.frombuffer(buffer.getvalue(), dtype=np.uint8)

    @staticmethod
    def deserialize_index(data):
        vectors = np.load(BytesIO(data.tobytes()), allow_pickle=False)
        index = FakeIndex(vectors.shape[1])
        index.add(vectors)
        return index


class FakeCrossEncoder:
    def __init__(self):
        self.calls = []

    def predict(self, pairs, **kwargs):
        self.calls.extend(pairs)
        return [len(passage) for query, passage in pairs]


class AdapterTests(unittest.TestCase):
    def test_encoder_initializes_before_faiss_import(self):
        import builtins
        events = []
        real_import = builtins.__import__
        class Encoder:
            def __init__(self, *args, **kwargs):
                events.append("encoder_init")
        def importing(name, *args, **kwargs):
            if name == "sentence_transformers":
                events.append("sentence_transformers_import")
                return SimpleNamespace(SentenceTransformer=Encoder)
            if name == "faiss":
                events.append("faiss_import")
                return FakeFaiss
            return real_import(name, *args, **kwargs)
        with patch("builtins.__import__", side_effect=importing):
            encoder, faiss = _dependencies("model", None, "cpu", None, None)
        self.assertEqual(events, ["sentence_transformers_import", "encoder_init", "faiss_import"])
        self.assertEqual(encoder.max_seq_length, 512)
        self.assertIs(faiss, FakeFaiss)

    def test_e5_prefix_and_exact_score(self):
        enc = FakeEncoder()
        d = DenseRetriever.build(["a", "b"], ["fuel", "transport"],
                                 encoder=enc, faiss_module=FakeFaiss)
        self.assertEqual(d.search("fuel", 10), [("a", 1.0), ("b", 0.0)])
        self.assertEqual(enc.calls, ["passage: fuel", "passage: transport", "query: fuel"])
        self.assertEqual(d.search("   "), [])
        self.assertEqual(d.search("fuel", 0), [])

    def test_index_roundtrip_and_fingerprint(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "Masaüstü"
            DenseRetriever.build(["a", "b"], ["fuel", "transport"], encoder=FakeEncoder(),
                                 faiss_module=FakeFaiss).save(path)
            loaded = DenseRetriever.load(path, ["a", "b"], ["fuel", "transport"],
                                         encoder=FakeEncoder(), faiss_module=FakeFaiss)
            self.assertEqual(loaded.search("transport")[0][0], "b")
            with self.assertRaisesRegex(ValueError, "corpus/order"):
                DenseRetriever.load(path, ["b", "a"], ["transport", "fuel"],
                                    encoder=FakeEncoder(), faiss_module=FakeFaiss)
            with self.assertRaisesRegex(ValueError, "corpus/order"):
                DenseRetriever.load(path, ["a", "b"], ["changed", "transport"],
                                    encoder=FakeEncoder(), faiss_module=FakeFaiss)
            with (path / "index.faiss").open("ab") as file:
                file.write(b"corrupted")
            with self.assertRaisesRegex(ValueError, "checksum"):
                DenseRetriever.load(path, ["a", "b"], ["fuel", "transport"],
                                    encoder=FakeEncoder(), faiss_module=FakeFaiss)

    def test_cross_encoder_pairs_and_shape(self):
        model = FakeCrossEncoder()
        r = CrossEncoderReranker(model=model)
        self.assertEqual(r.score("fuel", ["aa", "bbb"]), [2.0, 3.0])
        self.assertEqual(model.calls, [("fuel", "aa"), ("fuel", "bbb")])
        self.assertEqual(r.score("fuel", []), [])


class FixedRetriever:
    def __init__(self, hits, barrier=None):
        self.hits = hits
        self.barrier = barrier

    def search(self, query, k=200):
        if self.barrier:
            self.barrier.wait(timeout=2)
        return self.hits[:k]


class FixedReranker:
    def score(self, query, passages):
        return [10.0 if "third" in p else 1.0 for p in passages]


def make_corpus():
    docs = [{"doc_id": doc, **{field: doc for field in FIELDS}} for doc in ["A", "B", "C"]]
    chunks = [
        {"doc_id": "A", "chunk_id": "opaque-a", "text": "first"},
        {"doc_id": "A", "chunk_id": "opaque-a2", "text": "first other"},
        {"doc_id": "B", "chunk_id": "opaque-b", "text": "second"},
        {"doc_id": "C", "chunk_id": "opaque-c", "text": "third"},
    ]
    return Corpus(docs, chunks)


class EngineTests(unittest.TestCase):
    def make_engine(self, barrier=None):
        return SearchEngine(
            make_corpus(),
            FixedRetriever([("opaque-a", 10), ("opaque-a2", 9), ("opaque-b", 3)], barrier),
            FixedRetriever([("opaque-b", .9), ("opaque-c", .8), ("opaque-a2", .7)], barrier),
            FixedReranker(), rerank_depth=3,
        )

    def test_unique_document_ranks_and_metadata(self):
        engine = self.make_engine()
        ids = engine.search("x", "bm25", 3)["results"]
        self.assertEqual([row["doc_id"] for row in ids], ["A", "B"])
        self.assertEqual([row["bm25_rank"] for row in ids], [1, 2])
        self.assertEqual(ids[0]["chunk_id"], "opaque-a")
        self.assertEqual(ids[0]["passage"], "first")
        self.assertIsNone(ids[0]["dense_rank"])

    def test_hybrid_and_reranking(self):
        e = self.make_engine()
        result = e.compare("x", 3)
        self.assertEqual(set(result["modes"]), set(MODES))
        hybrid = result["modes"]["hybrid"]["results"]
        self.assertEqual([r["doc_id"] for r in hybrid], ["B", "A", "C"])
        self.assertAlmostEqual(hybrid[0]["score"], 1/62+1/61)
        self.assertEqual(hybrid[0]["dense_rank"], 1)
        self.assertEqual(result["modes"]["hybrid_rerank"]["results"][0]["doc_id"], "C")
        self.assertIn("rerank_ms", result["modes"]["hybrid_rerank"]["timings"])
        self.assertNotIn("rerank_ms", result["modes"]["hybrid"]["timings"])

    def test_compare_returns_both_document_ranks_even_beyond_display_cutoff(self):
        e = self.make_engine()
        result = e.compare("x", 1)
        bm25 = result["modes"]["bm25"]["results"][0]
        dense = result["modes"]["dense"]["results"][0]
        self.assertEqual((bm25["doc_id"], bm25["bm25_rank"], bm25["dense_rank"]), ("A", 1, 3))
        self.assertEqual((dense["doc_id"], dense["bm25_rank"], dense["dense_rank"]), ("B", 2, 1))

    def test_factory_passes_texts_to_both_index_loaders(self):
        corpus = make_corpus()
        fake_bm = Mock()
        fake_dense = Mock()
        fake_ce = Mock()
        fake_bm.load.return_value = FixedRetriever([])
        fake_dense.load.return_value = FixedRetriever([])
        with patch.dict(sys.modules, {"backend.retrieval.bm25": SimpleNamespace(BM25Retriever=fake_bm)}), \
             patch("backend.retrieval.engine.Corpus.from_jsonl", return_value=corpus), \
             patch("backend.retrieval.dense.DenseRetriever", fake_dense), \
             patch("backend.retrieval.rerank.CrossEncoderReranker", fake_ce):
            engine = SearchEngine.from_indexes(docs_path=Path("docs"), chunks_path=Path("chunks"),
                                                bm25_index_path=Path("bm"), dense_index_path=Path("dense"))
        fake_bm.load.assert_called_once_with(Path("bm"), corpus.chunk_ids, texts=corpus.texts)
        fake_dense.load.assert_called_once_with(Path("dense"), corpus.chunk_ids, corpus.texts, device=None)
        self.assertIs(engine.corpus, corpus)

    def test_pool_candidates_reuse_single_retrieval_per_method(self):
        engine = self.make_engine()
        engine.bm25.search = Mock(wraps=engine.bm25.search)
        engine.dense.search = Mock(wraps=engine.dense.search)
        engine.reranker.score = Mock(wraps=engine.reranker.score)
        candidates = engine.candidate_rankings("x", 2)
        self.assertEqual(set(candidates), set(MODES))
        engine.bm25.search.assert_called_once()
        engine.dense.search.assert_called_once()
        engine.reranker.score.assert_called_once()
        for mode, ids in candidates.items():
            separate = [row["doc_id"] for row in engine.search("x", mode, 2)["results"]]
            self.assertEqual(ids, separate)
        with self.assertRaises(ValueError):
            engine.candidate_rankings("x", 4)

    def test_hybrid_retrieval_is_parallel(self):
        # Neither fake search returns before the other reaches the barrier.
        e = self.make_engine(Barrier(2))
        self.assertEqual(e.search("x", "hybrid", 3)["results"][0]["doc_id"], "B")

    def test_empty_bm25_keeps_dense_and_depth_guard(self):
        e = self.make_engine()
        e.bm25 = FixedRetriever([])
        self.assertEqual(e.search("x", "hybrid", 3)["results"][0]["doc_id"], "B")
        with self.assertRaises(ValueError):
            e.search("x", "hybrid_rerank", 4)

    def test_unknown_chunk_fails_loudly(self):
        e = self.make_engine()
        e.bm25 = FixedRetriever([("absent", 10)])
        with self.assertRaisesRegex(ValueError, "unknown chunk"):
            e.search("x", "bm25")

    def test_invalid_corpus_metadata(self):
        with self.assertRaises(ValueError):
            Corpus([{"doc_id": "a"}], [{"doc_id": "a", "chunk_id": "b", "text":"x"}])


class SourceIndependentContractTests(unittest.TestCase):
    def test_agreed_fingerprint_algorithm_with_fictional_input(self):
        import hashlib
        ids, texts = ["fictional_0", "fictional_1"], ["Örnek A", "Örnek B"]
        serialized = "".join(json.dumps([cid, text], ensure_ascii=False) + "\n"
                             for cid, text in zip(ids, texts))
        expected = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        self.assertEqual(corpus_fingerprint(ids, texts), expected)
        self.assertNotEqual(corpus_fingerprint(ids[::-1], texts[::-1]), expected)

    def test_compare_schema_with_fictional_documents(self):
        corpus = make_corpus()
        bm25 = FixedRetriever([("opaque-a", 2), ("opaque-b", 1)])
        dense = FixedRetriever([("opaque-b", .9), ("opaque-c", .7)])
        engine = SearchEngine(corpus, bm25, dense, FixedReranker(), rerank_depth=3)
        output = engine.compare("development check", 3)
        fields = {"rank", "doc_id", "score", "chunk_id", "passage", "bm25_rank", "dense_rank", *FIELDS}
        for mode in MODES:
            result = output["modes"][mode]
            self.assertEqual(set(result), {"query", "mode", "results", "timings"})
            self.assertGreaterEqual(result["timings"]["total_ms"], 0)
            for row in result["results"]:
                self.assertEqual(set(row), fields)
                self.assertEqual(corpus.chunks[row["chunk_id"]]["doc_id"], row["doc_id"])


@unittest.skipUnless(os.environ.get("TENDERAI_APPROVED_SAMPLE_DIR"), "approved external development sample not supplied")
class ApprovedSampleContractTests(unittest.TestCase):
    def test_approved_sample_schema_and_fingerprint(self):
        path = Path(os.environ["TENDERAI_APPROVED_SAMPLE_DIR"])
        corpus = Corpus.from_jsonl(path / "docs.jsonl", path / "chunks.jsonl")
        import hashlib
        expected = hashlib.sha256("".join(
            json.dumps([cid, text], ensure_ascii=False) + "\n"
            for cid, text in zip(corpus.chunk_ids, corpus.texts)
        ).encode("utf-8")).hexdigest()
        self.assertEqual(corpus_fingerprint(corpus.chunk_ids, corpus.texts), expected)
        # The supplied Izmir sample is development-only; verify its exact
        # file snapshots as well as the ordered corpus fingerprint.
        from backend.eval.dataset_gate import file_sha256, validate_final_dataset
        manifest_path = Path(__file__).resolve().parents[1] / "docs" / "izmir_development_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["purpose"], "development")
        self.assertEqual(file_sha256(path / "docs.jsonl"), manifest["docs_sha256"])
        self.assertEqual(file_sha256(path / "chunks.jsonl"), manifest["chunks_sha256"])
        self.assertEqual(expected, manifest["corpus_sha256"])
        self.assertEqual((len(corpus.docs), len(corpus.chunks)), (15,15))
        self.assertEqual({row["doc_id"] for row in corpus.chunks.values()}, set(corpus.docs))
        self.assertNotIn("0", corpus.docs)
        self.assertTrue(all(doc["url"] == "https://eislem.izmir.bel.tr/tr/IhaleSonucDetay/" + doc_id for doc_id, doc in corpus.docs.items()))
        self.assertTrue(all(row["chunk_id"] == row["doc_id"] + "_0" for row in corpus.chunks.values()))
        with self.assertRaisesRegex(ValueError, "development-only"):
            validate_final_dataset(manifest_path, path / "docs.jsonl", path / "chunks.jsonl")

if __name__ == "__main__":
    unittest.main()
