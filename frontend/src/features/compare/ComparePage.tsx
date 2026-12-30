import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  METHODS, commonDocumentCount, normalizeComparison, safeSourceUrl,
  type CompareResponse, type CompareRow, type LoadComparison,
  type MethodDefinition, type ModeResult, type SourceAttribution,
} from "./compareData";
import "./compare.css";

const ms = (value: number) => new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 }).format(value) + " ms";

function ResultCard({ row, selected, toggle }: {
  row: CompareRow; selected: boolean; toggle: () => void;
}) {
  const link = safeSourceUrl(row.url);
  return (
    <article className="ta-result" data-highlight={selected}>
      <div className="ta-result-head">
        <span className="ta-rank" aria-label={"Sıra " + row.rank}>{row.rank}</span>
        <h3>{row.title}</h3>
      </div>
      <p className="ta-institution">{row.institution}</p>
      <p className="ta-meta">{[row.city, row.tender_type, row.tender_date].filter(Boolean).join(" · ")}</p>
      <dl className="ta-scores">
        <div><dt>BM25 sırası</dt><dd>{row.bm25_rank ?? "—"}</dd></div>
        <div><dt>Dense sırası</dt><dd>{row.dense_rank ?? "—"}</dd></div>
      </dl>
      {row.passage && <details className="ta-passage"><summary>İlgili metin parçası</summary><p>{row.passage}</p></details>}
      <div className="ta-result-footer">
        <span>İhale {row.doc_id}</span>
        {link && <a href={link} target="_blank" rel="noopener noreferrer">Kaynak sayfası</a>}
        <button type="button" onClick={toggle} aria-pressed={selected}>
          {selected ? "Vurguyu kaldır" : "Diğer yöntemlerde göster"}
        </button>
      </div>
    </article>
  );
}

function MethodColumn({ method, data, selectedId, select, development }: {
  method: MethodDefinition; data: ModeResult; selectedId: string | null; development: boolean;
  select: (id: string | null) => void;
}) {
  return (
    <section className="ta-method" aria-label={method.title}>
      <header className="ta-method-header">
        <div><h2>{method.title}</h2><p>{method.subtitle}</p></div>
        <div className="ta-timing"><strong>{development ? "Örnek" : ms(data.timings.total_ms)}</strong><span>{data.results.length} ihale</span></div>
      </header>
      {data.results.length ? (
        <div className="ta-result-list">
          {data.results.map(row => <ResultCard key={row.doc_id} row={row} selected={selectedId === row.doc_id}
            toggle={() => select(selectedId === row.doc_id ? null : row.doc_id)} />)}
        </div>
      ) : <p className="ta-empty">Bu yöntem sonuç döndürmedi.</p>}
    </section>
  );
}

function Attribution({ source }: { source: SourceAttribution }) {
  const dataUrl = safeSourceUrl(source.sourceUrl);
  const licenseUrl = safeSourceUrl(source.licenseUrl);
  const fallback = source.fallbackUrl ? safeSourceUrl(source.fallbackUrl) : undefined;
  return <footer className="ta-attribution">
    Kaynak: {dataUrl ? <a href={dataUrl} target="_blank" rel="noopener noreferrer">{source.label}</a> : source.label}
    {" · "}{licenseUrl ? <a href={licenseUrl} target="_blank" rel="noopener noreferrer">{source.licenseLabel}</a> : source.licenseLabel}
    {fallback && <>{" · "}<a href={fallback} target="_blank" rel="noopener noreferrer">Genel sonuç sayfası</a></>}
    {source.changes && <p>{source.changes}</p>}
  </footer>;
}

export interface ComparePageProps {
  /** Efe's shared API client owns fetching; this page performs no HTTP calls itself. */
  loadComparison: LoadComparison;
  /** Optional explicitly labeled development results, not an automatic fallback. */
  initialData?: unknown;
  attribution?: SourceAttribution;
  /** Set when the parent API returns development/example data, even after a search. */
  developmentMode?: boolean;
}

export default function ComparePage({ loadComparison, initialData, attribution, developmentMode = false }: ComparePageProps) {
  const [data, setData] = useState<CompareResponse | null>(() =>
    initialData == null ? null : normalizeComparison(initialData));
  const [query, setQuery] = useState(data?.query ?? "");
  const [k, setK] = useState(10);
  const [sample, setSample] = useState(initialData != null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const clean = query.trim();
    if (!clean) return;
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    setData(null);
    setSample(developmentMode);
    setSelectedId(null);
    try {
      const response = await loadComparison(clean, k, { signal: controller.signal });
      if (!controller.signal.aborted) setData(normalizeComparison(response, clean));
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "Bir hata oluştu.");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <main className="ta-compare" aria-busy={busy}>
      <header className="ta-page-heading">
        <h1>Arama yöntemlerini karşılaştır</h1>
        <p>Aynı sorgu için dört yöntemle sıralanan ihaleleri inceleyin.</p>
      </header>
      <form className="ta-form" onSubmit={submit}>
        <label className="ta-query">İhale sorgusu
          <input name="query" type="search" value={query} required
            onChange={event => setQuery(event.target.value)} placeholder="Örn. bakım hizmeti" />
        </label>
        <label>Sonuç sayısı
          <select value={k} onChange={event => setK(Number(event.target.value))}>
            {[5, 10, 15, 20].map(n => <option value={n} key={n}>{n}</option>)}
          </select>
        </label>
        <button className="ta-search" type="submit" disabled={!query.trim()}>{busy ? "Yeni karşılaştırma" : "Karşılaştır"}</button>
      </form>
      {busy && <p className="ta-status" role="status">Arama yöntemleri çalıştırılıyor…</p>}
      {error && <p className="ta-error" role="alert">{error}</p>}
      {data && <>
        <div className="ta-overview">
          <div><strong>{data.query}</strong>{(sample || developmentMode) && <p>Geliştirme verisi — nihai deney sonucu değildir.</p>}</div>
          <p>Dört yöntemde ortak ihale: <strong>{commonDocumentCount(data)}</strong></p>
        </div>
        <p className="ta-note">Skor ölçekleri farklı olduğundan yöntem sıraları gösterilir.</p>
        <div className="ta-scroll" tabIndex={0} aria-label="Dört yöntem yan yana">
          <div className="ta-columns">
            {METHODS.map(method => <MethodColumn key={method.id} method={method} data={data.modes[method.id]}
              selectedId={selectedId} select={setSelectedId} development={sample || developmentMode} />)}
          </div>
        </div>
        {attribution && <Attribution source={attribution} />}
      </>}
    </main>
  );
}
