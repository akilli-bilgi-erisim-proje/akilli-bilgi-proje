import unittest
from backend.eval.query_checks import no_overlap_terms, no_overlap_by_mode, validate_hikmet_queries


class QueryCheckTest(unittest.TestCase):
    # Deliberately a toy tokenizer for test wiring, not Turkish preprocessing.
    @staticmethod
    def tokenize(text, mode="snowball"):
        return text.lower().split()

    def test_searches_all_target_passages(self):
        self.assertEqual(no_overlap_terms("fuel purchase", ["other", "fuel here"], self.tokenize), {"fuel"})
        self.assertEqual(no_overlap_terms("fuel purchase", ["other", "transport"], self.tokenize), set())

    def test_empty_query_is_not_valid(self):
        with self.assertRaises(ValueError):
            no_overlap_terms(" ", ["other"], self.tokenize)

    def test_prefix5_catches_overlap_snowball_missed(self):
        def analyzer(text, mode):
            if mode == "snowball":
                return ["taş"] if text == "taşıma" else ["taşımacılık"]
            return ["taşım"]
        result = no_overlap_by_mode("taşıma", ["taşımacılığı"], analyzer)
        self.assertEqual(result, {"snowball": set(), "prefix5": {"taşım"}})

    def test_empty_analyzer_output_in_either_mode_rejected(self):
        def analyzer(text, mode):
            return [] if mode == "prefix5" and text == "q" else [text]
        with self.assertRaises(ValueError):
            no_overlap_by_mode("q", ["p"], analyzer)

    def test_exact_allocation_and_overlap(self):
        rows = []
        kinds = ["lexical"] * 6 + ["semantic"] * 7 + ["constrained"] * 7
        for i, kind in enumerate(kinds, 21):
            row = {"qid": f"q{i}", "query": f"query{i}", "type": kind}
            if kind == "semantic":
                row.update(subtype="synonym" if i < 30 else "no_overlap", target_doc_id="D")
            rows.append(row)
        chunks = [{"doc_id": "D", "text": "target passage"}]
        validate_hikmet_queries(rows, chunks, self.tokenize)
        rows[9]["query"] = "target"
        with self.assertRaisesRegex(ValueError, "overlapping"):
            validate_hikmet_queries(rows, chunks, self.tokenize)


if __name__ == "__main__":
    unittest.main()
