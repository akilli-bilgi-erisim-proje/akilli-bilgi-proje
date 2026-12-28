"""Test seti etiketleme: havuzlama, yerel LLM ile puanlama ve kör insan puanlama dosyaları.

1) pool   : Her sorgu için bütün yöntemlerin ilk sonuçları birleştirilir (TREC havuzlaması). Havuza
            yalnızca dört ana yöntem değil, deneylerde ölçülecek bütün ayarlar girer. Böylece hiçbir
            deneyin ilk 10 sonucunda puanlanmamış ihale kalmaz.
2) judge  : Havuzdaki her (sorgu, ihale) çiftini, cevap üretenden FARKLI bir yerel model 0/1/2 puanlar.
            Yarıda kesilirse kaldığı yerden devam eder.
3) sheets : Üç kişinin birbirinden ve modelden habersiz puanlayacağı aynı 99 çifti CSV olarak yazar.

Dosyalar (data/qrels):
    queries.jsonl       girdi, 60 sorgu
    pool.json           havuz ve hangi veri, sorgu ve ayarlarla kurulduğu
    judgments.jsonl     modelin puanları ve gerekçeleri
    qrels.json          deneylerin okuduğu sonuç: {"q01": {"6177": 2}}
    human/<ad>.csv      boş puanlama dosyaları

Kullanım:
    uv run python -m backend.eval.labeling pool
    uv run python -m backend.eval.labeling judge
    uv run python -m backend.eval.labeling sheets
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path

import httpx

from backend import config
from backend.eval.query_checks import validate_no_overlap_queries
from backend.retrieval.engine import MODES, Corpus, SearchEngine
from backend.retrieval.fingerprint import data_fingerprints, fingerprint

POOL_DEPTH = 20     # dört ana yöntemden ve BM25 gövdeleme seçeneklerinden alınan ihale sayısı
VARIANT_DEPTH = 10  # diğer deney ayarlarından alınan ihale sayısı (ölçümler ilk 10 sonuca bakar)
STEM_MODES = ("none", "snowball", "prefix5")
JUDGE_MODEL = os.getenv("TENDERAI_JUDGE_MODEL", "gemma3:12b")
GRADES = (0, 1, 2)
GRADERS = ("enes", "hikmet", "efe")
SHEET_SIZE = 99
SHEET_COLUMNS = ("no", "qid", "doc_id", "sorgu", "baslik", "kurum", "tur", "usul", "tarih", "grade")

PROMPT = """Bir kamu ihale arama motorunun sonuçlarını değerlendiriyorsun. Verilen ihale, aramayı yapan kişinin bulmak istediği ihale mi?

Puanlar:
2 = Çok ilgili: aranan iş, ürün veya hizmet bu; farklı kelimelerle yazılmış olabilir. Aramada birim, yer, tür, usul veya tarih gibi bir koşul varsa ona da uyuyor.
1 = Kısmen ilgili: aranan konuyla gerçekten bağlantılı, ama başka bir iş ya da bir koşula uymuyor.
0 = İlgisiz: konusu farklı. Ortak olan yalnızca alım, hizmet, kiralama, bakım gibi genel bir kelimeyse de 0.

Örnek arama: "araç kiralama"
- "BİNEK OTOMOBİL KİRALANMASI HİZMETİ" -> 2 (aynı iş, farklı kelimeler)
- "ARAÇ YEDEK PARÇA ALIMI" -> 1 (konu araç, iş farklı)
- "FOTOKOPİ MAKİNESİ KİRALANMASI" -> 0 (yalnızca kiralama ortak)

Yalnızca JSON döndür: {{"gerekce": "<en fazla 12 kelime>", "puan": <0, 1 veya 2>}}

Arama: "{query}"

İhale:
Başlık: {title}
Kurum: {institution}
Tür: {tender_type}
Usul: {procedure}
İhale tarihi: {tender_date}"""

SCHEMA = {"type": "object", "properties": {"gerekce": {"type": "string"}, "puan": {"type": "integer", "enum": list(GRADES)}},
          "required": ["gerekce", "puan"]}


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def read_queries(path: Path) -> list[dict]:
    queries = read_jsonl(path)
    if not queries:
        raise ValueError(f"{path.name}: hiç sorgu yok")
    for query in queries:
        if not str(query.get("qid", "")).strip() or not str(query.get("query", "")).strip():
            raise ValueError(f"{path.name}: qid veya query boş: {query}")
    if repeated := [qid for qid, n in Counter(q["qid"] for q in queries).items() if n > 1]:
        raise ValueError(f"{path.name}: yinelenen qid: {repeated}")
    return queries


# --- 1) Havuzlama ---------------------------------------------------------------------------------

class CachedReranker:
    """Aynı (sorgu, metin) çiftini farklı deney ayarları için yeniden puanlamaz."""

    def __init__(self, reranker):
        self.reranker, self.scores = reranker, {}

    def score(self, query: str, passages: list[str]) -> list[float]:
        new = [p for p in dict.fromkeys(passages) if (query, p) not in self.scores]
        if new:
            self.scores.update(zip([(query, p) for p in new], self.reranker.score(query, new)))
        return [self.scores[query, p] for p in passages]


def build_pool(queries: list[dict], runs: list[tuple[SearchEngine, str, int]]) -> dict[str, list[str]]:
    """Her sorgu için `runs` içindeki (motor, yöntem, derinlik) sonuçlarının birleşimi.

    İhaleler ID sırasıyla yazılır; hangi yöntemin kaçıncı sırada bulduğu havuzdan anlaşılmaz.
    """
    pool = {}
    for query in queries:
        found = {row["doc_id"] for engine, mode, depth in runs
                 for row in engine.search(query["query"], mode, depth)["results"]}
        pool[query["qid"]] = sorted(found, key=lambda doc_id: (len(doc_id), doc_id))
    return pool


def load_runs(corpus: Corpus, index_dir: Path, device: str) -> tuple[list[tuple[SearchEngine, str, int]], list[str]]:
    """Deneylerde kullanılacak bütün arama ayarlarını kurar."""
    # Ağır kütüphaneler yalnızca havuz kurulurken gerekir. macOS'ta dense, FAISS'ten önce yüklenmelidir.
    from backend.eval.run_experiments import make_variants
    from backend.retrieval.bm25 import BM25Retriever
    from backend.retrieval.dense import DenseRetriever
    from backend.retrieval.rerank import CrossEncoderReranker

    dense = DenseRetriever.load(index_dir / "dense_e5", corpus.chunk_ids, corpus.texts, device=device)
    bm25 = {stem: BM25Retriever.load(index_dir / f"bm25_{stem}", corpus.chunk_ids, texts=corpus.texts)
            for stem in STEM_MODES}
    rerankers: dict[str, CachedReranker] = {}
    runs, names = [], []
    for variant in make_variants():
        model = variant.reranker_model
        if model not in rerankers:
            rerankers[model] = CachedReranker(CrossEncoderReranker(model, device=device))
        engine = SearchEngine(corpus, bm25[config.STEM_MODE], dense, rerankers[model],
                              rrf_k=variant.rrf_k, rerank_depth=variant.rerank_depth)
        runs.append((engine, variant.mode, POOL_DEPTH if variant.family == "main" else VARIANT_DEPTH))
        names.append(variant.name)
    for stem in STEM_MODES:
        if stem != config.STEM_MODE:
            engine = SearchEngine(corpus, bm25[stem], dense, rerankers[config.RERANK_MODEL])
            runs += [(engine, "bm25", POOL_DEPTH), (engine, "hybrid", VARIANT_DEPTH)]
            names += [f"bm25_{stem}", f"hybrid_{stem}"]
    return runs, names


def run_pool(folder: Path, index_dir: Path, device: str) -> None:
    from backend.retrieval.text_tr import analyze

    target = folder / "pool.json"
    if target.exists():
        raise SystemExit(f"{target} zaten var. Havuz dondurulur; yeniden kurmak için dosyayı bilerek silin.")
    queries = read_queries(folder / "queries.jsonl")
    corpus = Corpus.from_jsonl(config.DOCS_FILE, config.CHUNKS_FILE)
    validate_no_overlap_queries(queries, list(corpus.chunks.values()), analyze)
    if len(queries) != 60:
        print(f"UYARI: {len(queries)} sorgu var, nihai havuz 60 sorguyla kurulmalı.")
    runs, names = load_runs(corpus, index_dir, device)
    pool = build_pool(queries, runs)
    if empty := [qid for qid, docs in pool.items() if not docs]:
        raise SystemExit(f"Hiç ihale bulunamayan sorgular: {empty}")
    info = {"data_sha256": data_fingerprints(corpus.chunk_ids, corpus.texts)["data_sha256"],
            "queries_sha256": fingerprint(queries), "pool_depth": POOL_DEPTH, "variant_depth": VARIANT_DEPTH,
            "runs": names, "pool": pool}
    write_atomic(target, json.dumps(info, ensure_ascii=False, indent=1) + "\n")
    total = sum(map(len, pool.values()))
    print(f"{len(pool)} sorgu, {total} çift (sorgu başına ortalama {total / len(pool):.0f}) -> {target}")


def load_pool(folder: Path) -> tuple[dict[str, dict], dict[str, dict], dict[str, list[str]]]:
    """Sorguları, ihaleleri ve havuzu okur. Havuz kurulduktan sonra veri veya sorgular değiştiyse hata verir."""
    queries = read_queries(folder / "queries.jsonl")
    corpus = Corpus.from_jsonl(config.DOCS_FILE, config.CHUNKS_FILE)
    info = json.loads((folder / "pool.json").read_text(encoding="utf-8"))
    if info["data_sha256"] != data_fingerprints(corpus.chunk_ids, corpus.texts)["data_sha256"]:
        raise ValueError("havuz başka bir veriyle kurulmuş")
    if info["queries_sha256"] != fingerprint(queries):
        raise ValueError("sorgular havuz kurulduktan sonra değişmiş, havuzu yeniden kurun")
    return {q["qid"]: q for q in queries}, corpus.docs, info["pool"]


# --- 2) LLM ile puanlama --------------------------------------------------------------------------

def build_prompt(query: str, doc: dict) -> str:
    fields = {key: doc[key] or "belirtilmemiş" for key in ("title", "institution", "tender_type", "procedure", "tender_date")}
    return PROMPT.format(query=query, **fields)


def judge_one(client: httpx.Client, prompt: str, model: str) -> tuple[int, str]:
    response = client.post(f"{config.OLLAMA_URL}/api/chat", json={
        "model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
        "format": SCHEMA, "options": {"temperature": 0, "seed": 0, "num_ctx": 4096}})
    response.raise_for_status()
    answer = json.loads(response.json()["message"]["content"])
    if type(answer["puan"]) is not int or answer["puan"] not in GRADES:
        raise ValueError(f"geçersiz puan: {answer['puan']!r}")
    return answer["puan"], answer["gerekce"]


def judge_all(client: httpx.Client, queries: dict, docs: dict, pool: dict, log: Path, model: str) -> dict[str, dict[str, int]]:
    """Eksik puanları tamamlar ve bütün havuzun puanlarını döndürür.

    Her puan, modelin ve gönderilen metnin özetiyle saklanır. Sorgu, ihale, yönerge veya model
    değişirse eski puan kullanılmaz, çift yeniden puanlanır.
    """
    saved = {(r["qid"], r["doc_id"], r["key"]): r["grade"] for r in read_jsonl(log)} if log.exists() else {}
    qrels: dict[str, dict[str, int]] = {qid: {} for qid in pool}
    todo = []
    for qid, doc_ids in pool.items():
        for doc_id in doc_ids:
            prompt = build_prompt(queries[qid]["query"], docs[doc_id])
            key = sha256(f"{model}\n{prompt}".encode()).hexdigest()[:16]
            if (grade := saved.get((qid, doc_id, key))) is None:
                todo.append((qid, doc_id, key, prompt))
            else:
                qrels[qid][doc_id] = grade
    print(f"{sum(map(len, pool.values()))} çift, puanlanacak: {len(todo)}", flush=True)

    failed, started = [], time.perf_counter()
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as file:
        for done, (qid, doc_id, key, prompt) in enumerate(todo, start=1):
            try:
                grade, reason = judge_one(client, prompt, model)
            except (json.JSONDecodeError, KeyError, ValueError) as error:
                failed.append(f"{qid}/{doc_id}: {error}")
                continue
            qrels[qid][doc_id] = grade
            file.write(json.dumps({"qid": qid, "doc_id": doc_id, "grade": grade, "reason": reason,
                                   "model": model, "key": key}, ensure_ascii=False) + "\n")
            file.flush()
            if done % 100 == 0:
                left = (time.perf_counter() - started) / done * (len(todo) - done) / 60
                print(f"  {done}/{len(todo)}, kalan yaklaşık {left:.0f} dk", flush=True)
    if failed:
        raise RuntimeError(f"{len(failed)} çift puanlanamadı, komutu yeniden çalıştırın. İlki: {failed[0]}")
    return {qid: {doc_id: qrels[qid][doc_id] for doc_id in doc_ids} for qid, doc_ids in pool.items()}


def run_judge(folder: Path, model: str) -> None:
    if model == config.LLM_MODEL:
        raise SystemExit("Puanlayan model, cevap üreten modelden farklı olmalı.")
    queries, docs, pool = load_pool(folder)
    with httpx.Client(timeout=300) as client:
        qrels = judge_all(client, queries, docs, pool, folder / "judgments.jsonl", model)
    write_atomic(folder / "qrels.json", json.dumps(qrels, ensure_ascii=False, indent=1) + "\n")
    counts = Counter(grade for labels in qrels.values() for grade in labels.values())
    print(f"Puan dağılımı: {dict(sorted(counts.items()))} -> {folder / 'qrels.json'}")
    if none := [qid for qid, labels in qrels.items() if not any(labels.values())]:
        print(f"UYARI: ilgili ihalesi bulunmayan sorgular, elle bakın: {none}")


# --- 3) Kör insan puanlaması ----------------------------------------------------------------------

def choose_pairs(qrels: dict[str, dict[str, int]], size: int = SHEET_SIZE, seed: int = 42) -> list[tuple[str, str]]:
    """Modelin 0, 1 ve 2 verdiği çiftlerden eşit sayıda seçer; bir puan yetmezse kalanı diğerlerinden tamamlar.

    Rastgele seçimde çoğu çift ilgisiz çıkar ve kappa az sayıda ilgili çifte bağlı kalırdı. Örnek dengeli
    olduğu için buradaki uyum, bütün havuzdaki uyumun doğrudan tahmini değildir; raporda belirtilmelidir.
    """
    rng = random.Random(seed)
    groups = {grade: [(qid, doc_id) for qid, labels in sorted(qrels.items()) for doc_id, g in sorted(labels.items()) if g == grade]
              for grade in GRADES}
    if sum(map(len, groups.values())) < size:
        raise ValueError(f"havuzda {size} çift yok")
    for group in groups.values():
        rng.shuffle(group)
    chosen = [pair for group in groups.values() for pair in group[:size // len(GRADES)]]
    rest = [pair for group in groups.values() for pair in group[size // len(GRADES):]]
    return chosen + rng.sample(rest, size - len(chosen))


def write_sheet(path: Path, pairs: list[tuple[str, str]], queries: dict, docs: dict) -> None:
    """Puan sütunu boş CSV. Noktalı virgül ve BOM sayesinde Türkçe Excel doğrudan açar."""
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(SHEET_COLUMNS)
        for number, (qid, doc_id) in enumerate(pairs, start=1):
            doc = docs[doc_id]
            writer.writerow([number, qid, doc_id, queries[qid]["query"], doc["title"], doc["institution"],
                             doc["tender_type"], doc["procedure"], doc["tender_date"], ""])


def run_sheets(folder: Path) -> None:
    queries, docs, pool = load_pool(folder)
    qrels = json.loads((folder / "qrels.json").read_text(encoding="utf-8"))
    if {qid: set(labels) for qid, labels in qrels.items()} != {qid: set(doc_ids) for qid, doc_ids in pool.items()}:
        raise ValueError("qrels.json bu havuza ait değil, önce judge komutunu çalıştırın")
    human = folder / "human"
    if existing := [name for name in GRADERS if (human / f"{name}.csv").exists()]:
        raise SystemExit(f"Puanlama dosyası zaten var, üzerine yazılmadı: {existing}")
    human.mkdir(parents=True, exist_ok=True)
    pairs = choose_pairs(qrels)
    for name in GRADERS:
        # Herkes aynı çiftleri farklı sırayla görür; yorgunluk aynı çiftlere denk gelmez.
        order = sorted(pairs)
        random.Random(name).shuffle(order)
        write_sheet(human / f"{name}.csv", order, queries, docs)
    print(f"{len(GRADERS)} dosya, {len(pairs)} çift -> {human}")
    print("Herkes yalnızca kendi dosyasının grade sütununu 0, 1 veya 2 ile doldurur. Bitirene kadar "
          "qrels.json, judgments.jsonl ve diğer kişilerin dosyalarına bakılmaz.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test setini etiketler: pool, judge, sheets.")
    parser.add_argument("step", choices=("pool", "judge", "sheets"))
    parser.add_argument("--folder", type=Path, default=config.QRELS_DIR, help="sorgu ve etiket klasörü")
    parser.add_argument("--index-dir", type=Path, default=config.INDEX_DIR)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--model", default=JUDGE_MODEL, help="puanlayan Ollama modeli")
    args = parser.parse_args()
    if args.step == "pool":
        run_pool(args.folder, args.index_dir, args.device)
    elif args.step == "judge":
        run_judge(args.folder, args.model)
    else:
        run_sheets(args.folder)


if __name__ == "__main__":
    main()
