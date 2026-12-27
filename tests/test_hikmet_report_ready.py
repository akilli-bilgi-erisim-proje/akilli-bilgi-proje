import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from backend.eval.run_experiments import make_variants, run_suite, _write_csv
from backend.eval.report_tables import load_verified_run, render_report
from backend.retrieval.preflight import DEPENDENCIES, check_dense_manifest, ordered_hash
from backend.retrieval.engine import Corpus, FIELDS
from backend.eval.dataset_gate import file_sha256
from dataclasses import asdict


class ReportFixtureEngine:
    """Controlled test-only rankings, never a real result."""
    def search(self, query, mode, k):
        ids = ["b", "a"] if mode == "bm25" else ["a", "b"]
        return {"results": [{"doc_id":d} for d in ids], "timings":{"total_ms":2.0}}


class ReportReadyTest(unittest.TestCase):
    def test_preflight_checks_sentence_transformers_before_faiss(self):
        self.assertLess(list(DEPENDENCIES).index("sentence_transformers"), list(DEPENDENCIES).index("faiss"))

    @staticmethod
    def make_test_run(path):
        queries = []
        for i in range(1,61):
            row = {"qid":f"q{i:02}", "query":f"fictional {i}",
                   "type":"lexical" if i<=20 else "semantic" if i<=40 else "constrained"}
            if 21<=i<=40:
                row["subtype"] = "synonym" if i<=30 else "no_overlap"
            queries.append(row)
        qrels = {q["qid"]:{"a":2,"b":0} for q in queries}
        variants = make_variants(rrf_values=[10,60], depths=[10,30])
        per_query, summary, stats = run_suite(lambda _: ReportFixtureEngine(), variants, queries, qrels)
        meta={
            "dataset_decision":{"purpose":"final","decision_status":"confirmed","dataset_id":"fictional-test-only"},
            "dataset_hashes":{k:"a"*64 for k in ("docs","chunks","queries","qrels","bm25_index","dense_index","dataset_manifest")},
            "corpus_sha256":"b"*64,"document_count":2,"chunk_count":2,
            "variants":[asdict(v) for v in variants],"precision_recall_k":10,"mrr_cutoff":10,
            "binary_relevance_threshold":1,"device_requested":"cpu","python":"3.12",
            "e5_model":"fictional","e5_revision":None,"unpinned_model_revision":True,
        }
        (path/"run_metadata.json").write_text(json.dumps(meta),encoding="utf-8")
        for name, rows in [("per_query",per_query),("summary",summary),("wilcoxon",stats)]:
            _write_csv(path/(name+".csv"),rows)

    def test_complete_report_and_stale_table_rejection(self):
        with TemporaryDirectory() as td:
            path=Path(td)
            self.make_test_run(path)
            meta, summary, stats=load_verified_run(path)
            result=render_report(meta, summary, stats)
            self.assertIn("no_overlap (n=10)",result)
            self.assertIn("Holm p",result)
            self.assertIn("MRR@10",result)
            # A corrupted summary must never be copied into the final report.
            lines=(path/"summary.csv").read_text().splitlines()
            fields=lines[1].split(","); index=lines[0].split(",").index("ndcg_at_10")
            fields[index]="0.12345"
            lines[1]=",".join(fields)
            (path/"summary.csv").write_text("\n".join(lines)+"\n")
            with self.assertRaisesRegex(ValueError,"table mismatch"):
                load_verified_run(path)

    def test_development_run_is_rejected(self):
        with TemporaryDirectory() as td:
            path=Path(td)
            (path/"run_metadata.json").write_text(json.dumps({"dataset_decision":{"purpose":"development","decision_status":"confirmed"}}))
            with self.assertRaisesRegex(ValueError,"confirmed final"):
                load_verified_run(path)

    def test_preflight_detects_wrong_or_corrupt_index(self):
        docs=[{"doc_id":"fixture",**{field:"fictional" for field in FIELDS}}]
        corpus=Corpus(docs,[{"doc_id":"fixture","chunk_id":"fixture_0","text":"fictional"}])
        with TemporaryDirectory() as td:
            d=Path(td)
            index=d/"index.faiss"
            index.write_bytes(b"fictional adapter fixture, not a FAISS index")
            meta={"format":2,"hash_scheme":"ordered-json-utf8-lf-v1","corpus_sha256":ordered_hash(corpus),
                  "count":1,"dimension":3,"model":"fixture","index_sha256":file_sha256(index)}
            (d/"manifest.json").write_text(json.dumps(meta))
            self.assertEqual(check_dense_manifest(d,corpus)["dimension"],3)
            index.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"checksum"):
                check_dense_manifest(d,corpus)


if __name__=="__main__":
    unittest.main()
