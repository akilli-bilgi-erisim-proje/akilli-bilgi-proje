import type { LoadComparison } from './features/compare/compareData'

export const apiCompare: LoadComparison = async (q, k, { signal }) => {
  const response = await fetch(`/api/compare?q=${encodeURIComponent(q)}&k=${k}`, { signal })
  if (!response.ok) throw new Error('Arama sunucusundan yanıt alınamadı.')
  return response.json()
}
