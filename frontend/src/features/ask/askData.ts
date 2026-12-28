import type { CompareRow } from '../compare/compareData'

/** `/api/ask` cevabının bir satırı. Her satırda bu alanlardan yalnızca biri bulunur. */
export interface AskLine {
  sources?: CompareRow[]
  text?: string
  cited?: number[]
  error?: string
}

/** Soruyu gönderir ve cevabın satırlarını sunucudan geldikçe verir. */
export async function* apiAsk(question: string, signal: AbortSignal): AsyncGenerator<AskLine> {
  const response = await fetch(`/api/ask?q=${encodeURIComponent(question)}`, { signal })
  if (!response.ok || !response.body) throw new Error('Arama sunucusundan yanıt alınamadı.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let unfinished = '' // Ağdan gelen parça satırın ortasında bitebilir, kalanı sonraki parçayla tamamlanır.
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    const lines = (unfinished + value).split('\n')
    unfinished = lines.pop() ?? ''
    for (const line of lines) yield JSON.parse(line) as AskLine
  }
}

/**
 * Cevabı düz metin ve kaynak numarası parçalarına ayırır: "Sayaç [1, 2]." → ["Sayaç ", 1, 2, "."]
 * Listede olmayan bir kaynağı gösteren numaralar tıklanamayacağı için düz metin kalır.
 */
export function splitCitations(answer: string, sourceCount: number): (string | number)[] {
  return answer.split(/(\[[\d,\s]+\])/).flatMap<string | number>((part, index) => {
    if (index % 2 === 0) return part // Tek sayılı sıradakiler köşeli parantezli numaralardır.
    const numbers = (part.match(/\d+/g) ?? []).map(Number).filter((n) => n >= 1 && n <= sourceCount)
    return numbers.length > 0 ? numbers : part
  })
}
