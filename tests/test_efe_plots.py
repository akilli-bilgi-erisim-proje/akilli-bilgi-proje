import json
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from backend.eval import plots
from backend.eval.run_experiments import _write_csv, make_variants, run_suite

KINDS = ["lexical"] * 20 + ["synonym"] * 10 + ["no_overlap"] * 10 + ["constrained"] * 20
HASHES = ("docs", "chunks", "queries", "qrels", "bm25_index", "dense_index", "dataset_manifest")


class FakeEngine:
    """Uydurma motor: BM25 yalnızca kelime eşleşmeli sorgularda doğru ihaleyi ilk sıraya koyar, diğerleri hepsinde."""

    def __init__(self, spec):
        self.times = {"bm25": 2, "dense": 40, "hybrid": 45, "hybrid_rerank": 30 * spec.rerank_depth}

    def search(self, query, mode, k):
        ranking = ["iyi", "kotu"] if mode != "bm25" or query.startswith("lexical") else ["kotu", "iyi"]
        return {"results": [{"doc_id": doc} for doc in ranking], "timings": {"total_ms": self.times[mode]}}


def make_run(folder, purpose="final"):
    """run_experiments ile aynı biçimde, uydurma sonuçlu bir deney klasörü yazar."""
    queries = []
    for i, kind in enumerate(KINDS, start=1):
        semantic = {"type": "semantic", "subtype": kind} if kind in ("synonym", "no_overlap") else {"type": kind}
        queries.append({"qid": f"q{i:02}", "query": f"{kind} {i}", **semantic})
    qrels = {q["qid"]: {"iyi": 2, "kotu": 0} for q in queries}
    variants = make_variants()
    per_query, summary, tests = run_suite(FakeEngine, variants, queries, qrels)
    for name, rows in (("per_query", per_query), ("summary", summary), ("wilcoxon", tests)):
        _write_csv(folder / f"{name}.csv", rows)
    metadata = {"dataset_decision": {"purpose": purpose, "decision_status": "confirmed", "dataset_id": "uydurma"},
                "dataset_hashes": dict.fromkeys(HASHES, "a" * 64), "corpus_sha256": "b" * 64, "document_count": 2,
                "chunk_count": 2, "variants": [asdict(v) for v in variants], "precision_recall_k": 10, "mrr_cutoff": 10,
                "binary_relevance_threshold": 1}
    (folder / "run_metadata.json").write_text(json.dumps(metadata), encoding="utf-8")


def texts(ax):
    return [text.get_text() for text in ax.texts]


class IntervalTests(unittest.TestCase):
    def test_interval_surrounds_the_mean_and_is_repeatable(self):
        values = [0.0, 0.2, 0.4, 0.6, 1.0] * 4
        low, high = plots.mean_interval(values)
        self.assertTrue(0 < low < sum(values) / len(values) < high < 1)
        self.assertEqual((low, high), plots.mean_interval(values))

    def test_equal_values_have_no_uncertainty(self):
        self.assertEqual(plots.mean_interval([0.5] * 10), (0.5, 0.5))


class PlotTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.run_dir, self.output = Path(folder.name) / "deney", Path(folder.name) / "grafikler"
        self.run_dir.mkdir()

    def run_main(self):
        with (patch("sys.argv", ["plots", "--run-dir", str(self.run_dir), "--output-dir", str(self.output)]),
              redirect_stdout(StringIO())):
            plots.main()

    def test_charts_show_the_numbers_of_the_experiment(self):
        make_run(self.run_dir)
        figures = plots.draw_all(plots.load_run(self.run_dir))
        # Doğru ihale ikinci sıradaysa NDCG = 1 / log2(3) = 0,63. BM25'in ortalaması: (20 x 1 + 40 x 0,63) / 60 = 0,75.
        ndcg, time = figures["yontemler"].axes
        self.assertEqual(texts(ndcg), ["0,75", "1,00", "1,00", "1,00"])
        self.assertEqual(texts(time), ["2 ms", "40 ms", "45 ms", "900 ms"])
        self.assertEqual([label.get_text() for label in ndcg.get_yticklabels()], list(plots.METHODS.values()))
        by_type = {ax.get_title(): texts(ax)[0] for ax in figures["sorgu_turleri"].axes}
        self.assertEqual(by_type, {"Kelime eşleşmeli\n(20 sorgu)": "1,00", "Eş anlamlı\n(10 sorgu)": "0,63",
                                   "Ortak kelimesiz\n(10 sorgu)": "0,63", "Koşullu\n(20 sorgu)": "0,63"})
        self.assertEqual(texts(figures["rerank_derinligi"].axes[1]), ["300 ms", "600 ms", "900 ms", "1,5 sn"])

    def test_interval_uses_only_the_queries_of_the_group(self):
        make_run(self.run_dir)
        rows = {row["query_group"]: row for row in plots.load_run(self.run_dir) if row["name"] == "bm25"}
        self.assertEqual(rows["lexical"]["ci95"], (1, 1))
        low, high = rows["all"]["ci95"]
        self.assertTrue(low < rows["all"]["ndcg_at_10"] < high)

    def test_all_charts_are_saved_and_can_be_redrawn(self):
        make_run(self.run_dir)
        for _ in range(2):
            self.run_main()
        files = sorted(self.output.iterdir())
        self.assertEqual([file.stem for file in files],
                         ["rerank_derinligi", "rerank_modeli", "rrf_k", "sorgu_turleri", "yontemler"])
        self.assertTrue(all(file.read_bytes().startswith(b"\x89PNG") for file in files))

    def test_development_data_is_never_drawn(self):
        make_run(self.run_dir, purpose="development")
        with self.assertRaises(ValueError):
            self.run_main()
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
