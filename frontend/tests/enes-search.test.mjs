import { test } from 'node:test'
import assert from 'node:assert/strict'
import { parseSearch } from '../src/features/search/searchData.ts'

const row = (rank) => ({
  rank, doc_id: String(rank), title: 'Kurgusal ihale', institution: 'Örnek Birim', tender_type: '', procedure: '',
  tender_date: '', ikn: '', url: 'https://example.invalid/1', score: 1, passage: 'metin',
})
const reply = (changes) => ({ query: 'park', mode: 'bm25', results: [row(1), row(2)], timings: { total_ms: 3 }, ...changes })

test('geçerli yanıt ve boş sonuç listesi kabul edilir', () => {
  assert.equal(parseSearch(reply(), 'park', 'bm25').results.length, 2)
  assert.deepEqual(parseSearch(reply({ results: [] }), 'park', 'bm25').results, [])
})
test('başka sorguya veya yönteme ait yanıt reddedilir', () => {
  assert.throws(() => parseSearch(reply(), 'yol', 'bm25'), /farklı/)
  assert.throws(() => parseSearch(reply(), 'park', 'dense'), /farklı/)
})
test('eksik alan, bozuk sıra ve geçersiz gövde reddedilir', () => {
  const { url: _, ...withoutUrl } = row(1)
  for (const results of [[withoutUrl], [row(2)], [null]]) {
    assert.throws(() => parseSearch(reply({ results }), 'park', 'bm25'), /eksik/)
  }
  for (const body of [null, {}, reply({ timings: {} })]) assert.throws(() => parseSearch(body, 'park', 'bm25'), /geçersiz/)
})
