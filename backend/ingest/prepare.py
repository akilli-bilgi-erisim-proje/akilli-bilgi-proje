"""Ham İzmir ihale kayıtlarını ortak veri formatına çevirir (docs/VERI-FORMATI.md).

Girdi : data/raw/izmir_ihaleler.jsonl   (fetch_izmir.py çıktısı)
Çıktı : <hedef>/docs.jsonl ve <hedef>/chunks.jsonl

Aynı ham veri, satır sırası değişse de her zaman aynı çıktıyı üretir.

Kullanım:
    uv run python -m backend.ingest.prepare
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from backend import config
from backend.ingest.fetch_izmir import RAW_FILE

DETAIL_URL = "https://eislem.izmir.bel.tr/tr/IhaleSonucDetay/{}"
CHUNK_WORDS = 200
OVERLAP_WORDS = 50
MIN_TAIL_WORDS = 30


def clean(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def clean_ikn(value: str | None) -> str:
    """`2026 /123` ve `2024//123` düzeltilir; numara biçiminde olmayan değerler boş bırakılır."""
    ikn = re.sub(r"/+", "/", re.sub(r"\s+", "", value or ""))
    return ikn if re.fullmatch(r"\d{4}/\d+", ikn) else ""


def is_inactive(row: dict) -> bool:
    return bool(row.get("SilindiMi")) or not row.get("AktifMi", True)


def select_records(rows: list[dict]) -> tuple[list[dict], Counter]:
    """Her IhaleId için en güncel kaydı seçer, ardından silinmiş, pasif ve başlıksız olanları eler.

    API kayıtları yineler ve 0 kimlikli kaydı her sayfada gönderir. Eleme seçimden sonra yapılır:
    en güncel hali pasif olan bir ihalenin eski, aktif kopyası kullanılmaz.
    """
    stats: Counter = Counter()
    latest: dict[int, tuple] = {}
    for row in rows:
        if not row["IhaleId"]:
            stats["sifir_kimlik"] += 1
            continue
        # Tarih eşitse önce pasif kayıt, sonra içerik esas alınır: seçim satır sırasına bağlı kalmaz.
        key = (row.get("GuncellenmeTarihi") or "", is_inactive(row), json.dumps(row, sort_keys=True, ensure_ascii=False))
        old = latest.get(row["IhaleId"])
        stats["yinelenen"] += old is not None
        if old is None or key > old[0]:
            latest[row["IhaleId"]] = (key, row)
    kept = []
    for ihale_id in sorted(latest):
        row = latest[ihale_id][1]
        if is_inactive(row):
            stats["silinmis_veya_pasif"] += 1
        elif not clean(row.get("IhaleTanimi")):
            stats["basliksiz"] += 1
        else:
            kept.append(row)
    return kept, stats


def to_doc(row: dict) -> dict:
    doc_id, title, unit = str(row["IhaleId"]), clean(row["IhaleTanimi"]), clean(row.get("BirimAdi"))
    kind, procedure = clean(row.get("Turu")), clean(row.get("Usulu"))
    opened_by = ", ".join(filter(None, (clean(row.get("IhaleAcanBirimAdi")), clean(row.get("IhaleAcanDaireBaskanligi")))))
    date = row.get("IhaleTarihi")
    parts = [title, *(f"{label}: {value}" for label, value in
                      (("Tür", kind), ("Usul", procedure), ("Birim", unit), ("İhaleyi açan", opened_by)) if value)]
    return {
        "doc_id": doc_id, "ad_no": "", "title": title,
        "institution": f"İzmir Büyükşehir Belediyesi {unit}".strip(),
        "city": "İZMİR", "county": "", "tender_type": kind, "procedure": procedure,
        "tender_date": datetime.fromisoformat(date).strftime("%d.%m.%Y %H:%M") if date else "",
        "ikn": clean_ikn(row.get("IhaleKayitNumarasi")), "categories": [],
        "url": DETAIL_URL.format(doc_id), "text": ". ".join(parts) + ".",
    }


def chunk_words(words: list[str]) -> list[str]:
    """200 kelimeyi aşan metni 50 kelime örtüşen pencerelere böler; çok kısa kuyruk ayrı parça olmaz."""
    chunks, start = [], 0
    while True:
        end = start + CHUNK_WORDS
        if len(words) - end < MIN_TAIL_WORDS:
            chunks.append(" ".join(words[start:]))
            return chunks
        chunks.append(" ".join(words[start:end]))
        start = end - OVERLAP_WORDS


def to_chunks(doc: dict) -> list[dict]:
    header = f"{doc['title']}. {doc['institution']}. {doc['city']}."
    return [{"chunk_id": f"{doc['doc_id']}_{i}", "doc_id": doc["doc_id"], "text": f"{header} {piece}"}
            for i, piece in enumerate(chunk_words(doc["text"].split()))]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")
    path.write_bytes(data)
    return sha256(data).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description="Ham İzmir verisini ortak formata çevirir.")
    ap.add_argument("--raw", type=Path, default=RAW_FILE)
    ap.add_argument("--output-dir", type=Path, default=config.DATA / "processed")
    args = ap.parse_args()

    with args.raw.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    records, stats = select_records(rows)
    if not records:
        raise SystemExit("Kullanılabilir kayıt yok.")
    docs = [to_doc(r) for r in records]
    chunks = [c for d in docs for c in to_chunks(d)]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Ham satır: {len(rows)} | ihale: {len(docs)} | parça: {len(chunks)} | elenen: {dict(stats)}")
    print(f"İhale numarası boş bırakılan: {sum(not d['ikn'] for d in docs)}")
    print(f"docs.jsonl   SHA-256: {write_jsonl(args.output_dir / 'docs.jsonl', docs)}")
    print(f"chunks.jsonl SHA-256: {write_jsonl(args.output_dir / 'chunks.jsonl', chunks)}")


if __name__ == "__main__":
    main()
