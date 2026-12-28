import type { LoadComparison, MethodId } from './features/compare/compareData'
import { parseSearch, type SearchResponse } from './features/search/searchData'

export const apiCompare: LoadComparison = async (q, k, { signal }) => {
  const response = await fetch(`/api/compare?q=${encodeURIComponent(q)}&k=${k}`, { signal })
  if (!response.ok) throw new Error('Arama sunucusundan yanıt alınamadı.')
  return response.json()
}

/** Tek yöntemle arama yapar. */
export async function apiSearch(q: string, mode: MethodId, k: number, signal: AbortSignal): Promise<SearchResponse> {
  const params = new URLSearchParams({ q, mode, k: String(k) })
  let response: Response
  try {
    response = await fetch(`/api/search?${params}`, { signal })
  } catch (error) {
    if (signal.aborted) throw error
    throw new Error('Arama sunucusuna ulaşılamadı.', { cause: error })
  }
  if (!response.ok) throw new Error('Arama sunucusundan yanıt alınamadı. Sunucunun açık olduğunu kontrol edin.')
  return parseSearch(await response.json(), q, mode)
}
