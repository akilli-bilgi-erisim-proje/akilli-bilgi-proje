export const METHODS = [
  { id: "bm25", title: "BM25", subtitle: "Anahtar kelime" },
  { id: "dense", title: "Dense", subtitle: "Anlamsal" },
  { id: "hybrid", title: "Hybrid", subtitle: "BM25 + Dense / RRF" },
  { id: "hybrid_rerank", title: "Hybrid + Rerank", subtitle: "Cross-Encoder" },
] as const;

export type MethodId = typeof METHODS[number]["id"];
export type MethodDefinition = typeof METHODS[number];

export interface CompareRow {
  rank: number;
  doc_id: string;
  title: string;
  institution: string;
  city: string;
  tender_date: string;
  ikn: string;
  url: string;
  passage: string;
  score: number;
  bm25_rank: number | null;
  dense_rank: number | null;
  // Optional engine metadata; Efe's minimum API can omit these.
  chunk_id?: string;
  tender_type?: string;
  procedure?: string;
}
export interface ModeResult {
  query: string;
  mode: MethodId;
  results: CompareRow[];
  timings: Record<string, number> & { total_ms: number };
}
export interface CompareResponse {
  query: string;
  modes: Record<MethodId, ModeResult>;
}

export interface SourceAttribution {
  label: string;
  sourceUrl: string;
  licenseLabel: string;
  licenseUrl: string;
  changes?: string;
  fallbackUrl?: string;
}

export type LoadComparison = (
  query: string, k: number, options: { signal: AbortSignal }
) => Promise<unknown>;

const record = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const present = (v: unknown): v is string => typeof v === "string" && v.trim().length > 0;
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const rankOrNull = (v: unknown): v is number | null => v === null ||
  (typeof v === "number" && Number.isInteger(v) && v >= 1);

export function normalizeComparison(payload: unknown, expectedQuery?: string): CompareResponse {
  if (!record(payload) || !present(payload.query) || !record(payload.modes)) {
    throw new Error("Karşılaştırma yanıtı geçersiz.");
  }
  const query = payload.query;
  if (expectedQuery !== undefined && query !== expectedQuery) {
    throw new Error("Yanıt farklı bir sorguya ait.");
  }
  const modes = {} as Record<MethodId, ModeResult>;
  for (const { id } of METHODS) {
    const mode = payload.modes[id];
    if (!record(mode) ||
        (mode.mode !== undefined && mode.mode !== id) ||
        (mode.query !== undefined && mode.query !== query) ||
        !Array.isArray(mode.results) || !record(mode.timings) ||
        !finite(mode.timings.total_ms) || mode.timings.total_ms < 0) {
      throw new Error(id + " sonucu eksik veya geçersiz.");
    }
    const seen = new Set<string>();
    const results: CompareRow[] = [];
    for (const [i, raw] of mode.results.entries()) {
      if (!record(raw) || raw.rank !== i + 1 || !present(raw.doc_id) ||
          seen.has(raw.doc_id) || !present(raw.title) || !finite(raw.score) ||
          !rankOrNull(raw.bm25_rank) || !rankOrNull(raw.dense_rank)) {
        throw new Error(id + " sıralamasında geçersiz ilan.");
      }
      const { institution, city, tender_date, ikn, url, passage } = raw;
      if (typeof institution !== "string" || typeof city !== "string" ||
          typeof tender_date !== "string" || typeof ikn !== "string" ||
          typeof url !== "string" || typeof passage !== "string") {
        throw new Error(id + " sonucunda eksik ilan alanı.");
      }
      const row: CompareRow = {
        rank: i + 1, doc_id: raw.doc_id, title: raw.title, score: raw.score,
        institution, city, tender_date, ikn, url, passage,
        bm25_rank: raw.bm25_rank, dense_rank: raw.dense_rank,
      };
      for (const field of ["chunk_id", "tender_type", "procedure"] as const) {
        if (typeof raw[field] === "string") row[field] = raw[field];
      }
      results.push(row);
      seen.add(row.doc_id);
    }
    const timings: ModeResult["timings"] = { total_ms: mode.timings.total_ms };
    for (const [key, value] of Object.entries(mode.timings)) {
      if (finite(value) && value >= 0) timings[key] = value;
    }
    modes[id] = { query, mode: id, results, timings };
  }
  return { query, modes };
}

export function commonDocumentCount(payload: CompareResponse): number {
  const ids = METHODS.map(({ id }) => new Set(payload.modes[id].results.map(row => row.doc_id)));
  return [...ids[0]!].filter(doc => ids.slice(1).every(set => set.has(doc))).length;
}

export function safeSourceUrl(value: string): string | undefined {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : undefined;
  } catch {
    return undefined;
  }
}
