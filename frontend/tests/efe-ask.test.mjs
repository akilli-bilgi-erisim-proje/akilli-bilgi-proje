import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { apiAsk, splitCitations } from '../src/features/ask/askData.ts'

const realFetch = globalThis.fetch
afterEach(() => {
  globalThis.fetch = realFetch
})

/** Sunucunun cevabını, verilen büyüklükte parçalara bölerek gönderen sahte fetch. */
function fakeServer(text, chunkSize, status = 200) {
  const bytes = new TextEncoder().encode(text)
  globalThis.fetch = async (url) => {
    fakeServer.url = url
    const body = new ReadableStream({
      start(controller) {
        for (let i = 0; i < bytes.length; i += chunkSize) controller.enqueue(bytes.slice(i, i + chunkSize))
        controller.close()
      },
    })
    return new Response(body, { status })
  }
}

async function ask(question) {
  const lines = []
  for await (const line of apiAsk(question, new AbortController().signal)) lines.push(line)
  return lines
}

test('cevap satırları, ağ onları nereden bölerse bölsün aynı okunur', async () => {
  const expected = [{ sources: [] }, { text: 'İhale günü ' }, { text: 'şudur [1].' }, { cited: [1] }]
  const body = expected.map((line) => JSON.stringify(line) + '\n').join('')
  for (const chunkSize of [1, 7, 10_000]) {
    fakeServer(body, chunkSize)
    assert.deepEqual(await ask('Hangi gün & saat?'), expected)
  }
  assert.equal(fakeServer.url, '/api/ask?q=Hangi%20g%C3%BCn%20%26%20saat%3F')
})

test('sunucu hatası anlaşılır bir mesaja dönüşür', async () => {
  fakeServer('', 1, 502)
  await assert.rejects(ask('soru'), /yanıt alınamadı/)
})

test('kaynak numaraları metinden ayrılır, geçersiz numaralar metin kalır', () => {
  assert.deepEqual(splitCitations('Sayaç [1, 2] ve boru [3].', 3), ['Sayaç ', 1, 2, ' ve boru ', 3, '.'])
  assert.deepEqual(splitCitations('Sayaç [9]', 3), ['Sayaç ', '[9]', ''])
  assert.deepEqual(splitCitations('Yazılıyor [1', 3), ['Yazılıyor [1'])
})
