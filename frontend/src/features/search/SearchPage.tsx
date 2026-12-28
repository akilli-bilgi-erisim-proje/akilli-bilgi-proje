import { useEffect, useRef, useState, type FormEvent } from 'react'
import { apiSearch } from '../../api'
import { METHODS, safeSourceUrl, type MethodId } from '../compare/compareData'
import type { SearchResponse, SearchRow } from './searchData'
import './search.css'

const METHOD_LABELS: Record<MethodId, string> = {
  bm25: 'Kelime eşleşmesi (BM25)',
  dense: 'Anlamsal (Dense)',
  hybrid: 'Birleşik (Hybrid)',
  hybrid_rerank: 'Birleşik + yeniden sıralama (Hybrid + Rerank)',
}

const duration = (ms: number) =>
  ms < 1000 ? `${Math.max(1, Math.round(ms))} ms` : `${(ms / 1000).toLocaleString('tr-TR', { maximumFractionDigits: 1 })} sn`

function Result({ row }: { row: SearchRow }) {
  const link = safeSourceUrl(row.url)
  const details = [
    ['Tür', row.tender_type],
    ['Usul', row.procedure],
    ['İhale tarihi', row.tender_date],
    ['İhale kayıt no', row.ikn],
  ].filter(([, value]) => value)

  return (
    <li className="search-result">
      <h2>
        {link ? (
          <a href={link} target="_blank" rel="noopener noreferrer">
            {row.title}
          </a>
        ) : (
          row.title
        )}
      </h2>
      <p>{row.institution}</p>
      <dl>
        {details.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </li>
  )
}

function SearchPage() {
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<MethodId>('hybrid')
  const [k, setK] = useState(10)
  const [data, setData] = useState<SearchResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // Yeni arama başlayınca veya sayfa kapanınca süren istek iptal edilir; geç gelen eski cevap gösterilmez.
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = query.trim()
    if (!text) return
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    setError('')
    setData(null)
    try {
      const response = await apiSearch(text, mode, k, controller.signal)
      if (!controller.signal.aborted) setData(response)
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Bir hata oluştu.')
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return (
    <main className="search-page" aria-busy={busy}>
      <h1>İhale ara</h1>
      <form onSubmit={submit}>
        <label className="search-query">
          Ne arıyorsunuz?
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Örn. bisiklet yolu yapımı"
            required
          />
        </label>
        <label>
          Yöntem
          <select value={mode} onChange={(event) => setMode(event.target.value as MethodId)}>
            {METHODS.map(({ id }) => (
              <option key={id} value={id}>
                {METHOD_LABELS[id]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Sonuç sayısı
          <select value={k} onChange={(event) => setK(Number(event.target.value))}>
            {[5, 10, 20].map((count) => (
              <option key={count}>{count}</option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={!query.trim()}>
          Ara
        </button>
      </form>

      <div role="status">
        {busy && <p>Aranıyor…</p>}
        {data && data.results.length > 0 && (
          <p>
            “{data.query}” için ilk {data.results.length} ihale · {METHOD_LABELS[data.mode]} · {duration(data.totalMs)}
          </p>
        )}
        {data && data.results.length === 0 && (
          <p>
            “{data.query}” için sonuç yok. Farklı kelimeler deneyin
            {data.mode === 'bm25' && ' veya anlamsal aramayı seçin'}.
          </p>
        )}
      </div>
      {error && (
        <p className="search-error" role="alert">
          {error}
        </p>
      )}
      {data && data.results.length > 0 && (
        <ol>
          {data.results.map((row) => (
            <Result key={row.doc_id} row={row} />
          ))}
        </ol>
      )}

      <footer>
        Kaynak:{' '}
        <a href="https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri" target="_blank" rel="noopener noreferrer">
          İzmir Büyükşehir Belediyesi, Sonuçlanan İhale Bilgileri
        </a>{' '}
        (
        <a href="https://creativecommons.org/licenses/by/4.0/deed.tr" target="_blank" rel="noopener noreferrer">
          CC BY 4.0
        </a>
        ), ortak biçime dönüştürüldü.
      </footer>
    </main>
  )
}

export default SearchPage
