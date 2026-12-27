import { test } from "node:test";
import assert from "node:assert/strict";
import { METHODS, normalizeComparison, commonDocumentCount, safeSourceUrl }
  from "../src/features/compare/compareData.ts";

const query = "örnek hizmet & bakım";
function row(doc_id, rank, otherRank) {
  return { rank, doc_id, score: 1 / rank, title: "Kurgusal hizmet örneği",
    institution: "Örnek Kurum", city: "Örnek İl",
    tender_date: "", ikn: "", url: "https://example.invalid/fixture/"+doc_id,
    passage: "Test için üretilen kurgu metin.", bm25_rank: rank, dense_rank: otherRank };
}
// Exactly Efe's minimum contract: no nested mode/query nor optional metadata.
const fixture = { query, modes: Object.fromEntries(METHODS.map(({id}) => [
  id, { results: [row("fictional-a", 1, 2), row("fictional-b", 2, 1)],
        timings: { total_ms: 1.5 } },
])) };

test("Efe's exact minimal four-mode response is accepted", () => {
  const response = normalizeComparison(fixture, query);
  assert.equal(response.query, query);
  assert.equal(response.modes.bm25.query, query);
  assert.equal(response.modes.bm25.mode, "bm25");
  assert.equal(commonDocumentCount(response), 2);
  assert.equal(response.modes.dense.results[0].chunk_id, undefined);
});
test("optional engine metadata remains available", () => {
  const input = structuredClone(fixture);
  input.modes.bm25.mode = "bm25";
  input.modes.bm25.query = query;
  Object.assign(input.modes.bm25.results[0], { chunk_id:"fictional-a_0", tender_type:"Hizmet", procedure:"" });
  const response = normalizeComparison(input);
  assert.equal(response.modes.bm25.results[0].chunk_id, "fictional-a_0");
  assert.equal(response.modes.bm25.results[0].tender_type, "Hizmet");
});
test("empty lists, absent source fields and null ranks are legitimate", () => {
  const input = structuredClone(fixture);
  input.modes.bm25.results = [];
  input.modes.dense.results[0].bm25_rank = null;
  input.modes.dense.results[0].passage = "";
  const response = normalizeComparison(input);
  assert.equal(response.modes.bm25.results.length, 0);
  assert.equal(response.modes.dense.results[0].bm25_rank, null);
  assert.equal(commonDocumentCount(response), 0);
});
test("missing mode, wrong query and duplicate document are rejected", () => {
  const copy = structuredClone(fixture);
  assert.throws(() => normalizeComparison(copy, "different"), /farklı/);
  delete copy.modes.dense;
  assert.throws(() => normalizeComparison(copy), /dense/);
  const duplicated = structuredClone(fixture);
  duplicated.modes.bm25.results[1].doc_id = duplicated.modes.bm25.results[0].doc_id;
  assert.throws(() => normalizeComparison(duplicated), /geçersiz/);
});
test("bad ranks and timings cannot become result data", () => {
  const broken = structuredClone(fixture);
  broken.modes.dense.results[0].dense_rank = 0;
  assert.throws(() => normalizeComparison(broken), /geçersiz/);
  const noTime = structuredClone(fixture);
  delete noTime.modes.hybrid.timings.total_ms;
  assert.throws(() => normalizeComparison(noTime), /hybrid/);
});
test("unsafe links are rejected", () => {
  assert.equal(safeSourceUrl("javascript:alert(1)"), undefined);
  assert.equal(safeSourceUrl("file:///tmp/foo"), undefined);
  assert.equal(safeSourceUrl("https://example.invalid/fixture/1"), "https://example.invalid/fixture/1");
});
