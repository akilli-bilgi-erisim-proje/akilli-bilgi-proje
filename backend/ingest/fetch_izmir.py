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
import os
import time
from pathlib import Path

import httpx

from backend import config

API_URL = "https://openapi.izmir.bel.tr/api/ibb/ihalesonuclari"
PAGE_SIZE = 20  # servisin izin verdiği en yüksek değer
MAX_PAGES = 2000  # sonsuz döngüye karşı üst sınır
END_PAGES = 4  # verinin bittiğini kabul etmek için art arda gereken ihalesiz sayfa sayısı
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


def fetch_all(client: httpx.Client, *, delay: float = 1.0, sleep=time.sleep) -> tuple[list[dict], int]:
    """Veri bitene kadar bütün sayfaları okur; satırları ve servisin bildirdiği toplamı döndürür.

    Sayfa sayısı `toplamKayitSayisi` değerinden hesaplanamaz: servis ihalelerin çoğunu iki kez gönderir.
    Her sayfada ayrıca 0 kimlikli bir kayıt vardır; veri bittiğinde yalnızca o gelir. Son sayfa dışındaki
    her sayfada 0 kimlikli kayıt hariç tam PAGE_SIZE satır olmalıdır, değilse sayfa eksik gelmiştir.
    Tek bir ihalesiz sayfa son sayılmaz: art arda END_PAGES sayfa ihalesiz gelmelidir. Aralarından biri
    ihale içeriyorsa önceki sayfa hatalı boş gelmiştir ve indirme hatayla durur.

    Servis, bildirdiği toplamdaki bazı ihaleleri hiçbir sayfada listelemez (27.12.2026: 2.432 yerine 2.262).
    Bu yüzden iki sayının farklı olması hata sayılmaz, yalnızca ekrana yazılır.
    """
    rows: list[dict] = []
    total = previous = None
    empty = 0
    for page in range(1, MAX_PAGES + 1):
        if page > 1:
            sleep(delay)
        data = fetch_page(client, page, sleep=sleep)
        if total not in (None, data["toplamKayitSayisi"]):
            raise RuntimeError("indirme sırasında kaynak değişti, yeniden çalıştırın")
        total = data["toplamKayitSayisi"]
        count = sum(bool(row["IhaleId"]) for row in data["ihaleler"])
        if count > PAGE_SIZE:
            raise RuntimeError(f"sayfa {page}: beklenenden fazla kayıt ({count})")
        if count and previous is not None and previous < PAGE_SIZE:
            raise RuntimeError(f"sayfa {page - 1} eksik geldi: {previous}/{PAGE_SIZE} kayıt")
        previous = count
        if not count:
            empty += 1
            if empty < END_PAGES:
                continue
            if not rows:
                raise RuntimeError("servis hiç ihale döndürmedi")
            return [{k: v for k, v in row.items() if k not in DROPPED_FIELDS} for row in rows], total
        rows += data["ihaleler"]
        if page % 20 == 0:
            print(f"  {page} sayfa", flush=True)
    raise RuntimeError(f"{MAX_PAGES} sayfada veri bitmedi")


def main() -> None:
    ap = argparse.ArgumentParser(description="İzmir açık ihale verisini indirir.")
    ap.add_argument("--output", type=Path, default=RAW_FILE)
    ap.add_argument("--delay", type=float, default=1.0, help="sayfalar arası bekleme (sn)")
    args = ap.parse_args()

    with httpx.Client(timeout=30) as client:
        rows, total = fetch_all(client, delay=args.delay)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    os.replace(tmp, args.output)
    unique = len({r["IhaleId"] for r in rows if r["IhaleId"]})
    print(f"{len(rows)} satır, {unique} tekil ihale (servisin bildirdiği toplam: {total}) -> {args.output}")


if __name__ == "__main__":
    main()
