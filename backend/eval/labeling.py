"""Test seti etiketleme: havuzlama, yerel LLM ile puanlama ve kör insan puanlama dosyaları.

1) pool   : Her sorgu için bütün yöntemlerin ilk sonuçları birleştirilir (TREC havuzlaması). Havuza
            yalnızca dört ana yöntem değil, deneylerde ölçülecek bütün ayarlar girer. Böylece hiçbir
            deneyin ilk 10 sonucunda puanlanmamış ihale kalmaz.
2) judge  : Havuzdaki her (sorgu, ihale) çiftini, cevap üretenden FARKLI bir yerel model 0/1/2 puanlar.
            Yarıda kesilirse kaldığı yerden devam eder.
3) sheets : Üç kişinin birbirinden ve modelden habersiz puanlayacağı aynı 99 çifti CSV olarak yazar.

4) check  : Deney çıktısının bu havuz ve puanlarla yapıldığını, ilk sonuçlarda puansız ihale kalmadığını denetler.

Dosyalar (data/qrels):
    queries.jsonl       girdi, 60 sorgu
    pool.json           havuz; kurulduğu veri, sorgular, arama ayarları, model sürümleri ve indeks özetleri
    judgments.jsonl     modelin puanları ve gerekçeleri
    qrels.json          deneylerin okuduğu sonuç: {"q01": {"6177": 2}}
    qrels_info.json     qrels.json dosyasının özeti, ait olduğu havuz ve puanlayan model
    human/<ad>.csv      boş puanlama dosyaları

Kullanım:
    uv run python -m backend.eval.labeling pool
    uv run python -m backend.eval.labeling judge
    uv run python -m backend.eval.labeling sheets
    uv run python -m backend.eval.labeling check --results <deney çıktısı klasörü>
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import time
from collections import Counter
from dataclasses import asdict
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
    tmp.write_text(text, encoding="utf-8", newline="\n")  # Windows \r\n yazarsa dosyanın özeti tutmaz.
    os.replace(tmp, path)


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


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


def model_revision(model: str) -> str:
    """Modelin Hugging Face'teki sürüm numarası (commit). İndirilen dosya bu numarayı taşıyan klasördedir."""
    from huggingface_hub import hf_hub_download

    return Path(hf_hub_download(model, "config.json")).parent.name


def load_runs(corpus: Corpus, index_dir: Path, device: str) -> tuple[list[tuple[SearchEngine, str, int]], dict]:
    """Deneylerde kullanılacak bütün arama ayarlarını kurar; ayarların, modellerin ve indekslerin kimliğini de döndürür."""
    # Ağır kütüphaneler yalnızca havuz kurulurken gerekir. macOS'ta dense, FAISS'ten önce yüklenmelidir.
    from backend.eval.run_experiments import _sha, make_variants
    from backend.retrieval.bm25 import BM25Retriever
    from backend.retrieval.dense import DenseRetriever
    from backend.retrieval.rerank import CrossEncoderReranker

    dense = DenseRetriever.load(index_dir / "dense_e5", corpus.chunk_ids, corpus.texts, device=device)
    if not dense.revision:
        raise SystemExit("Dense indeks, model sürümü belirtilmeden kurulmuş. İndeksi silip şu seçenekle yeniden kurun: "
                         f"--revision {model_revision(dense.model_name)}")
    bm25 = {stem: BM25Retriever.load(index_dir / f"bm25_{stem}", corpus.chunk_ids, texts=corpus.texts)
            for stem in STEM_MODES}
    rerankers: dict[str, CachedReranker] = {}
    revisions: dict[str, str] = {}
    runs, settings = [], []

    def add(engine: SearchEngine, depth: int, setting: dict) -> None:
        runs.append((engine, setting["mode"], depth))
        settings.append({**setting, "pooled_depth": depth})

    for variant in make_variants():
        model = variant.reranker_model
        if model not in rerankers:
            revisions[model] = model_revision(model)
            rerankers[model] = CachedReranker(CrossEncoderReranker(model, revision=revisions[model], device=device))
        engine = SearchEngine(corpus, bm25[config.STEM_MODE], dense, rerankers[model],
                              rrf_k=variant.rrf_k, rerank_depth=variant.rerank_depth)
        setting = {**asdict(variant), "reranker_revision": revisions[model], "stem": config.STEM_MODE}
        add(engine, POOL_DEPTH if variant.family == "main" else VARIANT_DEPTH, setting)
    for stem in STEM_MODES:
        if stem != config.STEM_MODE:
            engine = SearchEngine(corpus, bm25[stem], dense, rerankers[config.RERANK_MODEL])
            for mode, depth in (("bm25", POOL_DEPTH), ("hybrid", VARIANT_DEPTH)):
                add(engine, depth, {"name": f"{mode}_{stem}", "family": "stem", "mode": mode, "rrf_k": engine.rrf_k, "stem": stem})
    return runs, {
        "runs": settings, "candidate_depth": config.CHUNK_DEPTH,
        "e5_model": dense.model_name, "e5_revision": dense.revision, "reranker_revisions": revisions,
        "dense_index_sha256": _sha(index_dir / "dense_e5"),
        "bm25_index_sha256": {stem: _sha(index_dir / f"bm25_{stem}") for stem in STEM_MODES},
    }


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
    runs, identity = load_runs(corpus, index_dir, device)
    pool = build_pool(queries, runs)
    if empty := [qid for qid, docs in pool.items() if not docs]:
        raise SystemExit(f"Hiç ihale bulunamayan sorgular: {empty}")
    info = {"data_sha256": data_fingerprints(corpus.chunk_ids, corpus.texts)["data_sha256"],
            "queries_sha256": fingerprint(queries), **identity, "pool": pool}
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
        "model": model.partition("@")[0], "messages": [{"role": "user", "content": prompt}], "stream": False,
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


def model_digest(client: httpx.Client, model: str) -> str:
    """Ollama modelinin özeti. Aynı ad altında model güncellenirse değişir."""
    response = client.get(f"{config.OLLAMA_URL}/api/tags")
    response.raise_for_status()
    for item in response.json()["models"]:
        if item["name"] == model:
            return item["digest"]
    raise SystemExit(f"Ollama'da {model} bulunamadı. Önce şunu çalıştırın: ollama pull {model}")


def run_judge(folder: Path, model: str) -> None:
    qrels_file = folder / "qrels.json"
    if qrels_file.exists() or any((folder / "human").glob("*.csv")):
        raise SystemExit(f"{folder} içinde qrels.json veya insan puanlama dosyası zaten var, puanlar değiştirilmedi. "
                         "Başka bir model denemek için --folder ile ayrı bir klasör kullanın.")
    if model == config.LLM_MODEL:
        raise SystemExit("Puanlayan model, cevap üreten modelden farklı olmalı.")
    queries, docs, pool = load_pool(folder)
    with httpx.Client(timeout=300) as client:
        digest = model_digest(client, model)
        # Özet de anahtara girer: model güncellenirse eski sürümün puanları yenileriyle karışmaz.
        qrels = judge_all(client, queries, docs, pool, folder / "judgments.jsonl", f"{model}@{digest[:12]}")
    text = json.dumps(qrels, ensure_ascii=False, indent=1) + "\n"
    info = {"qrels_sha256": sha256(text.encode()).hexdigest(), "pool_sha256": file_sha256(folder / "pool.json"),
            "judge_model": model, "judge_digest": digest, "prompt_sha256": sha256(PROMPT.encode()).hexdigest()}
    write_atomic(folder / "qrels_info.json", json.dumps(info, indent=1) + "\n")
    write_atomic(qrels_file, text)
    counts = Counter(grade for labels in qrels.values() for grade in labels.values())
    print(f"Puan dağılımı: {dict(sorted(counts.items()))} -> {qrels_file}")
    if none := [qid for qid, labels in qrels.items() if not any(labels.values())]:
        print(f"UYARI: ilgili ihalesi bulunmayan sorgular, elle bakın: {none}")


def load_qrels(folder: Path) -> dict[str, dict[str, int]]:
    """Puanları okur; dosya sonradan değiştiyse veya başka bir havuza aitse hata verir."""
    info = json.loads((folder / "qrels_info.json").read_text(encoding="utf-8"))
    if info["qrels_sha256"] != file_sha256(folder / "qrels.json"):
        raise ValueError("qrels.json üretildikten sonra değişmiş")
    if info["pool_sha256"] != file_sha256(folder / "pool.json"):
        raise ValueError("qrels.json bu havuza ait değil")
    return json.loads((folder / "qrels.json").read_text(encoding="utf-8"))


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
    queries, docs, _ = load_pool(folder)
    qrels = load_qrels(folder)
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


# --- 4) Deney çıktısının denetimi -------------------------------------------------------------------

def find_problems(info: dict, metadata: dict, rows: list[dict], files: dict[str, str]) -> list[str]:
    """Deneyin havuzla aynı girdi ve ayarları kullanmadığı veya puansız ihale gördüğü yerleri listeler.

    `files`, sorgu ve qrels dosyalarının özetleridir; `rows`, deneyin per_query.csv satırlarıdır.
    run_experiments tek BM25 indeksi, run_stemming üç gövdeleme seçeneğinin indekslerini birlikte bildirir.
    """
    used = metadata["dataset_hashes"]
    pooled, bm25 = info["bm25_index_sha256"], used["bm25_index"]
    checks = [
        ("veri", metadata["corpus_sha256"] == info["data_sha256"]),
        ("sorgu dosyası", used["queries"] == files["queries"]),
        ("qrels dosyası", used["qrels"] == files["qrels"]),
        ("dense indeks", used["dense_index"] == info["dense_index_sha256"]),
        ("BM25 indeksi", bm25 == pooled if isinstance(bm25, dict) else bm25 in pooled.values()),
        ("E5 sürümü", metadata["e5_revision"] == info["e5_revision"]),
        ("aday derinliği", metadata["candidate_depth_chunks"] == info["candidate_depth"]),
    ]
    problems = [f"{name} havuzdakinden farklı" for name, same in checks if not same]
    for variant in metadata["variants"]:
        model, revision = variant["reranker_model"], variant["reranker_revision"]
        if variant["mode"] == "hybrid_rerank" and revision != info["reranker_revisions"].get(model):
            problems.append(f"{variant['name']}: {model} sürümü havuzdakiyle aynı değil veya belirtilmemiş ({revision})")
    missing = Counter()
    for row in rows:
        if int(row.get("threshold") or 1) == 1:  # İki eşik aynı sıralamayı ölçer, puansız ihale bir kez sayılır.
            missing[row["name"]] += int(row["unjudged_at_k"])
    problems += [f"{name}: ilk sonuçlarda {count} puansız ihale" for name, count in missing.items() if count]
    return problems


def run_check(folder: Path, results: Path) -> None:
    load_pool(folder)
    load_qrels(folder)
    info = json.loads((folder / "pool.json").read_text(encoding="utf-8"))
    metadata = json.loads((results / "run_metadata.json").read_text(encoding="utf-8"))
    with (results / "per_query.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    files = {name: file_sha256(folder / f"{name}{suffix}") for name, suffix in (("queries", ".jsonl"), ("qrels", ".json"))}
    if problems := find_problems(info, metadata, rows, files):
        raise SystemExit("Deney havuzla uyumlu değil:\n- " + "\n- ".join(problems))
    print("Deney bu havuz ve puanlarla yapılmış, ilk sonuçlarda puansız ihale yok.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test setini etiketler ve denetler.")
    parser.add_argument("step", choices=("pool", "judge", "sheets", "check"))
    parser.add_argument("--folder", type=Path, default=config.QRELS_DIR, help="sorgu ve etiket klasörü")
    parser.add_argument("--index-dir", type=Path, default=config.INDEX_DIR)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--model", default=JUDGE_MODEL, help="puanlayan Ollama modeli")
    parser.add_argument("--results", type=Path, help="check için run_experiments çıktı klasörü")
    args = parser.parse_args()
    if args.step == "pool":
        run_pool(args.folder, args.index_dir, args.device)
    elif args.step == "judge":
        run_judge(args.folder, args.model)
    elif args.step == "sheets":
        run_sheets(args.folder)
    elif args.results is None:
        parser.error("check için --results gerekli")
    else:
        run_check(args.folder, args.results)


if __name__ == "__main__":
    main()
