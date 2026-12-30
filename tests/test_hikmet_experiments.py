from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from backend.eval.run_experiments import (
    make_variants, run_suite, paired_wilcoxon, evaluate_variant, validate_final_inputs, rescore_rankings, summarize
)
from backend.retrieval.engine import MODES
from backend.eval.dataset_gate import file_sha256, validate_final_dataset


class FakeEngine:
    def __init__(self):
        self.calls = []
    def search(self, query, mode, k):
        self.calls.append((query, mode, k))
        ids = ["B", "A"] if mode == "bm25" else ["A", "B"]
        return {"results": [{"doc_id": d} for d in ids], "timings": {"total_ms": 2}}


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.queries = [
            {"qid":"q1", "query":"query one", "type":"lexical"},
            {"qid":"q2", "query":"query two", "type":"semantic", "subtype":"synonym"},
            {"qid":"q3", "query":"query three", "type":"semantic", "subtype":"no_overlap"},
        ]
        self.qrels = {q["qid"]: {"A": 2, "B": 0} for q in self.queries}

    def test_suite_and_grouped_tables(self):
        variants = make_variants(models=(("model-a", "rev-a"), ("model-b", "rev-b")))
        calls = []
        def factory(spec):
            calls.append(spec.name)
            return FakeEngine()
        rows, summaries, stats = run_suite(factory, variants,
                                           self.queries, self.qrels, k=1, mrr_cutoff=10)
        self.assertEqual(len(rows), len(variants)*3)
        self.assertLess(len(calls), len(variants))
        self.assertEqual(next(r["source_variant"] for r in rows if r["name"]=="rrf_k_60"), "hybrid")
        all_rows = {r["name"]: r for r in summaries if r["query_group"] == "all"}
        self.assertEqual(all_rows["bm25"]["precision_at_k"], 0)
        self.assertEqual(all_rows["dense"]["precision_at_k"], 1)
        self.assertEqual(all_rows["dense"]["mrr"], 1)
        self.assertEqual(all_rows["bm25"]["mrr"], .5)
        self.assertEqual(len(stats), 6)
        self.assertTrue(all(0 <= r["p_raw"] <= r["p_holm"] <= 1 for r in stats))
        self.assertEqual({r["query_group"] for r in summaries},
                         {"all", "lexical", "semantic", "synonym", "no_overlap"})
        self.assertEqual(Counter(v.family for v in variants)["reranker_model"], 2)

    def test_two_thresholds_reuse_rankings_and_match_independent_scoring(self):
        labels = {q["qid"]: {"A": 2, "B": 1} for q in self.queries}
        variants = make_variants()
        first, _, stats = run_suite(lambda _: FakeEngine(), variants, self.queries, labels, k=1)
        rescored = rescore_rankings(first, labels, k=1, threshold=2)
        independent, summary, second_stats = run_suite(
            lambda _: FakeEngine(), variants, self.queries, labels, k=1, threshold=2)
        self.assertEqual(rescored, independent)
        self.assertEqual(summarize(rescored), summary)
        self.assertEqual(paired_wilcoxon(rescored), stats)
        self.assertEqual(stats, second_stats)
        self.assertEqual(first[0]["precision_at_k"], 1)
        self.assertEqual(rescored[0]["precision_at_k"], 0)
        self.assertEqual(first[0]["ndcg_at_10"], rescored[0]["ndcg_at_10"])
        self.assertEqual(first[0]["ranking"], rescored[0]["ranking"])
        self.assertEqual(first[0]["latency_ms"], rescored[0]["latency_ms"])

    def test_rescore_rejects_unjudged_ndcg_or_mrr_position(self):
        rows, _, _ = run_suite(lambda _: FakeEngine(), make_variants(),
                               self.queries, self.qrels, k=1)
        # Every affected query and document is listed once, including positions
        # outside P@1 but inside NDCG@10/MRR@10.
        labels = {"q1": {"B": 1}, "q2": {"A": 2}, "q3": {"B": 1}}
        with self.assertRaisesRegex(ValueError, "unjudged results") as caught:
            rescore_rankings(rows, labels, k=1)
        message = str(caught.exception)
        for pair in ("q1/A", "q2/B", "q3/A"):
            self.assertEqual(message.count(pair), 1)
        self.assertIn("3 query/document pairs", message)
        self.assertIn("bm25", message)
        self.assertIn("hybrid_rerank", message)

    def test_warmup_depth_and_repeats(self):
        spec = make_variants()[0]
        engine = FakeEngine()
        rows = evaluate_variant(engine, spec, self.queries, self.qrels, k=1, repeats=3)
        self.assertEqual(len(engine.calls), 1+len(self.queries)*3)
        self.assertTrue(all(k == 10 for _,_,k in engine.calls))
        self.assertTrue(all(r["latency_ms"] == 2 for r in rows))

    def test_wilcoxon_all_equal_and_alignment_guard(self):
        rows = [{"family":"main", "mode":mode, "qid":q["qid"], "ndcg_at_10":.5}
                for mode in MODES for q in self.queries]
        stats = paired_wilcoxon(rows)
        self.assertTrue(all(r["p_raw"] == r["p_holm"] == 1 and r["nonzero_pairs"] == 0 for r in stats))
        with self.assertRaisesRegex(ValueError, "identical query"):
            paired_wilcoxon(rows[:-1])

    def test_rejects_development_sample_as_final(self):
        with self.assertRaisesRegex(ValueError, "q01"):
            validate_final_inputs(self.queries, self.qrels, {"A","B"})

    def test_final_dataset_requires_confirmed_and_matching_decision(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            docs, chunks, manifest = root/"docs", root/"chunks", root/"manifest"
            docs.write_text("fictional doc")
            chunks.write_text("fictional chunk")
            value = {"dataset_id":"fixture", "purpose":"development", "decision_status":"pending",
                     "source_description":"fictional unit-test fixture", "permission_basis":"author-created test text",
                     "docs_sha256":file_sha256(docs), "chunks_sha256":file_sha256(chunks)}
            manifest.write_text(json.dumps(value))
            with self.assertRaisesRegex(ValueError, "pending"):
                validate_final_dataset(manifest, docs, chunks)
            value.update(purpose="final", decision_status="confirmed")
            manifest.write_text(json.dumps(value))
            self.assertEqual(validate_final_dataset(manifest, docs, chunks)["dataset_id"], "fixture")
            chunks.write_text("changed")
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                validate_final_dataset(manifest, docs, chunks)

    def test_final_schema(self):
        rows = []
        for i in range(1, 61):
            row = {"qid":f"q{i:02}", "query":f"unique {i}",
                   "type":"lexical" if i<=20 else "semantic" if i<=40 else "constrained"}
            if 21<=i<=40:
                row.update(subtype="synonym" if i<=30 else "no_overlap", target_doc_id="A")
            rows.append(row)
        labels = {r["qid"]:{"A": 2} for r in rows}
        validate_final_inputs(rows, labels, {"A"})
        labels["q01"] = {"unknown":2}
        with self.assertRaisesRegex(ValueError, "invalid qrels"):
            validate_final_inputs(rows, labels, {"A"})


if __name__ == "__main__":
    unittest.main()
