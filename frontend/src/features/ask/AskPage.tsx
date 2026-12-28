import { useRef, useState, type FormEvent } from 'react'
import { safeSourceUrl, type CompareRow } from '../compare/compareData'
import { apiAsk, splitCitations } from './askData'
import './ask.css'

const cardId = (number: number) => `ask-source-${number}`

/** Cevaptaki numaraya tıklanınca kaynağın kartını açar ve ona gider. */
function openSource(number: number) {
  const card = document.getElementById(cardId(number))
  if (!(card instanceof HTMLDetailsElement)) return
  card.open = true
  card.scrollIntoView({ block: 'nearest' })
  card.querySelector('summary')?.focus()
}

function SourceCard({ number, row, cited }: { number: number; row: CompareRow; cited: boolean }) {
  const link = safeSourceUrl(row.url)
  return (
    <details className="ask-source" id={cardId(number)} data-cited={cited}>
      <summary>
        <span className="ask-number">{number}</span>
        <span>
          <strong>{row.title}</strong>
          <small>{[row.institution, row.tender_date, row.ikn && `İKN ${row.ikn}`].filter(Boolean).join(' · ')}</small>
          {cited && <small className="ask-used">Cevapta kullanıldı</small>}
        </span>
      </summary>
      <p>{row.passage}</p>
      {link && (
        <a href={link} target="_blank" rel="noopener noreferrer">
          Kaynak sayfası
        </a>
      )}
    </details>
  )
}

function AskPage() {
  const [question, setQuestion] = useState('')
  const [sources, setSources] = useState<CompareRow[]>([])
  const [answer, setAnswer] = useState('')
  const [cited, setCited] = useState<number[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const active = useRef<AbortController | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = question.trim()
    if (!text) return
    active.current?.abort() // Önceki cevap sürüyorsa bırakılır.
    const controller = new AbortController()
    active.current = controller
    setSources([])
    setAnswer('')
    setCited([])
    setError('')
    setBusy(true)
    try {
      for await (const line of apiAsk(text, controller.signal)) {
        if (controller.signal.aborted) return
        if (line.sources) setSources(line.sources)
        if (line.text) setAnswer((previous) => previous + line.text)
        if (line.cited) setCited(line.cited)
        if (line.error) setError(line.error)
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Bir hata oluştu.')
    } finally {
      if (active.current === controller) setBusy(false)
    }
  }

  return (
    <main className="ask" aria-busy={busy}>
      <h1>İhalelere soru sor</h1>
      <p className="ask-note">Cevap, bulunan ihalelere dayanarak yerel bir dil modeliyle üretilir. Hata yapabilir, kaynağından kontrol edin.</p>

      <form onSubmit={submit}>
        <label htmlFor="ask-question">Soru</label>
        <div>
          <input
            id="ask-question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Örn. Su sayacı alımının ihale tarihi nedir?"
            required
          />
          <button type="submit" disabled={!question.trim()}>
            Sor
          </button>
        </div>
      </form>

      {busy && !answer && <p role="status">{sources.length > 0 ? 'Cevap hazırlanıyor…' : 'İlgili ihaleler aranıyor…'}</p>}
      {answer && (
        <p className="ask-answer">
          {splitCitations(answer, sources.length).map((part, index) =>
            typeof part === 'string' ? (
              part
            ) : (
              <button key={index} type="button" aria-label={`Kaynak ${part}`} onClick={() => openSource(part)}>
                {part}
              </button>
            ),
          )}
        </p>
      )}
      {error && (
        <p className="ask-error" role="alert">
          {error}
        </p>
      )}
      {sources.length > 0 && (
        <section>
          <h2>Bulunan ihaleler</h2>
          {sources.map((row, index) => (
            <SourceCard key={row.doc_id} number={index + 1} row={row} cited={cited.includes(index + 1)} />
          ))}
        </section>
      )}
    </main>
  )
}

export default AskPage
