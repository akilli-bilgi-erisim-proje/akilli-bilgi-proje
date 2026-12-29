import type { MethodId } from '../compare/compareData'

export interface SearchRow {
  rank: number
  doc_id: string
  title: string
  institution: string
  tender_type: string
  procedure: string
  tender_date: string
  ikn: string
  url: string
}

export interface SearchResponse {
  query: string
  mode: MethodId
  results: SearchRow[]
  totalMs: number
}

const TEXT_FIELDS = ['doc_id', 'title', 'institution', 'tender_type', 'procedure', 'tender_date', 'ikn', 'url'] as const

/** API cevabını kontrol eder. Eksik veya başka bir aramaya ait cevap ekrana yansımadan hata verir. */
export function parseSearch(payload: unknown, query: string, mode: MethodId): SearchResponse {
  const data = payload as { query?: unknown; mode?: unknown; results?: unknown; timings?: { total_ms?: unknown } } | null
  const totalMs = data?.timings?.total_ms
  if (!Array.isArray(data?.results) || typeof totalMs !== 'number') throw new Error('Arama yanıtı geçersiz.')
  if (data.query !== query || data.mode !== mode) throw new Error('Yanıt farklı bir aramaya ait.')
  const results = data.results.map((raw, index) => {
    const row = raw as Record<string, unknown> | null
    if (row?.rank !== index + 1 || TEXT_FIELDS.some((field) => typeof row[field] !== 'string')) {
      throw new Error('Arama yanıtında eksik ihale bilgisi var.')
    }
    return row as unknown as SearchRow
  })
  return { query, mode, results, totalMs }
}
