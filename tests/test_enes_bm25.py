import json
import tempfile
import unittest
from pathlib import Path

from backend.retrieval.bm25 import BM25Retriever
from backend.retrieval.build_bm25 import read_chunks
from backend.retrieval.text_tr import analyze, tr_lower

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample" / "chunks.jsonl"


class AnalyzeTests(unittest.TestCase):
    def test_turkish_lowercase(self):
        self.assertEqual(tr_lower("IĞDIR İLANI"), "ığdır ilanı")

    def test_stopwords_punctuation_and_numbers(self):
        self.assertEqual(analyze("Okul ve park, 2026/123!", "none"), ["okul", "park", "2026", "123"])

    def test_empty_results(self):
        self.assertEqual(analyze(""), [])
        self.assertEqual(analyze("ve ile için"), [])

    def test_order_and_repeats_are_kept(self):
        self.assertEqual(analyze("park okul park", "none"), ["park", "okul", "park"])

    def test_stem_modes(self):
        self.assertEqual(analyze("taşımacılığı", "prefix5"), ["taşım"])
        self.assertEqual(analyze("okulun", "snowball"), ["okul"])
        with self.assertRaises(ValueError):
            analyze("okul", "bilinmeyen")


class Bm25Tests(unittest.TestCase):
    def setUp(self):
        self.ids, self.texts = read_chunks(SAMPLE)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "bm25"
        self.built = BM25Retriever.build(self.ids, self.texts)
        self.built.save(self.path)

    def test_round_trip_and_ranking(self):
        hits = BM25Retriever.load(self.path, self.ids, self.texts).search("vitrifiye malzemeleri", 5)
        self.assertEqual(hits, self.built.search("vitrifiye malzemeleri", 5))
        self.assertIn("VİTRİFİYE", self.texts[self.ids.index(hits[0][0])])
        scores = [s for _, s in hits]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(all(s > 0 for s in scores))

    def test_k_limit_and_no_match(self):
        self.assertEqual(len(self.built.search("alımı", 2)), 2)
        self.assertEqual(self.built.search("zzzz"), [])

    def test_invalid_k_is_rejected(self):
        for k in (-1, 2.5, True, None):
            with self.assertRaises(ValueError):
                self.built.search("alımı", k)
        self.assertEqual(self.built.search("alımı", 0), [])

    def test_changed_ids_are_rejected(self):
        for ids in (self.ids[::-1], self.ids[:-1]):
            with self.assertRaises(ValueError):
                BM25Retriever.load(self.path, ids)

    def test_changed_text_is_rejected(self):
        with self.assertRaises(ValueError):
            BM25Retriever.load(self.path, self.ids, [self.texts[0] + " ek", *self.texts[1:]])

    def test_missing_fingerprint_is_rejected(self):
        (self.path / "fingerprint.json").unlink()
        with self.assertRaisesRegex(ValueError, "build_bm25"):
            BM25Retriever.load(self.path, self.ids, self.texts)

    def test_duplicate_chunk_ids_are_rejected(self):
        p = self.path.parent / "chunks.jsonl"
        p.write_text((json.dumps({"chunk_id": "1_0", "doc_id": "1", "text": "a"}) + "\n") * 2, encoding="utf-8")
        with self.assertRaises(ValueError):
            read_chunks(p)


if __name__ == "__main__":
    unittest.main()
