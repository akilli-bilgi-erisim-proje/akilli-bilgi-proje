"""İzmir Büyükşehir Belediyesi'nin "Sonuçlanan İhale Bilgileri" açık verisini indirir.

Kaynak : https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri (CC BY 4.0)
Çıktı  : data/raw/izmir_ihaleler.jsonl (her satır bir API kaydı)

Bütün sayfalar eksiksiz alınmadan çıktı dosyası yazılmaz. IP adresi ve kullanıcı numarası
gibi projede gerekmeyen alanlar kaydedilmez.

Kullanım:
    uv run python -m backend.ingest.fetch_izmir
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path

import httpx

from backend import config

API_URL = "https://openapi.izmir.bel.tr/api/ibb/ihalesonuclari"
PAGE_SIZE = 20  # servisin izin verdiği en yüksek değer
RAW_FILE = config.DATA / "raw" / "izmir_ihaleler.jsonl"
DROPPED_FIELDS = ("KullaniciIp", "KullaniciId", "KullaniciBirimId")
RETRY_STATUS = {429, 500, 502, 503, 504}


def fetch_page(client: httpx.Client, page: int, *, retries: int = 5, sleep=time.sleep) -> dict:
    """Bir sayfayı alır; istek sınırı ve geçici hatalarda artan sürelerle bekleyip yeniden dener."""
    for attempt in range(retries + 1):
        try:
            r = client.get(API_URL, params={"sayfano": page, "sayi": PAGE_SIZE})
            if r.status_code not in RETRY_STATUS:
                r.raise_for_status()
                data = r.json()
                if not isinstance(data.get("ihaleler"), list) or not isinstance(data.get("toplamKayitSayisi"), int):
                    raise ValueError(f"sayfa {page}: beklenmeyen API yanıtı")
                return data
            reason = f"HTTP {r.status_code}"
        except httpx.TransportError as e:
            reason = type(e).__name__
        if attempt < retries:
            sleep(3 * 2 ** attempt)
    raise RuntimeError(f"sayfa {page} alınamadı: {reason}")


def fetch_all(client: httpx.Client, *, delay: float = 1.0, sleep=time.sleep) -> list[dict]:
    first = fetch_page(client, 1, sleep=sleep)
    total = first["toplamKayitSayisi"]
    pages = math.ceil(total / PAGE_SIZE)
    rows = list(first["ihaleler"])
    for page in range(2, pages + 1):
        sleep(delay)
        data = fetch_page(client, page, sleep=sleep)
        if data["toplamKayitSayisi"] != total:
            raise RuntimeError("indirme sırasında kaynak değişti, yeniden çalıştırın")
        if not data["ihaleler"]:
            raise RuntimeError(f"sayfa {page} boş geldi")
        rows += data["ihaleler"]
        if page % 20 == 0:
            print(f"  {page}/{pages} sayfa", flush=True)
    return [{k: v for k, v in row.items() if k not in DROPPED_FIELDS} for row in rows]


def main() -> None:
    ap = argparse.ArgumentParser(description="İzmir açık ihale verisini indirir.")
    ap.add_argument("--output", type=Path, default=RAW_FILE)
    ap.add_argument("--delay", type=float, default=1.0, help="sayfalar arası bekleme (sn)")
    args = ap.parse_args()

    with httpx.Client(timeout=30) as client:
        rows = fetch_all(client, delay=args.delay)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    os.replace(tmp, args.output)
    print(f"{len(rows)} satır -> {args.output}")


if __name__ == "__main__":
    main()
