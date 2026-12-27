"""İndekslerin, oluşturuldukları veriyle aynı veriyle yüklendiğini doğrulayan parmak izi.

İndeksler parçaları yalnızca sıra numarasıyla tutar. Veri ya da ID sırası değişirse arama hata vermeden
yanlış ilanları döndürür; parmak izi bu durumu yükleme anında yakalar.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable


def fingerprint(items: Iterable) -> str:
    """Sıraya duyarlı SHA-256. Her öğe tek satırlık JSON (UTF-8) + satır sonu olarak eklenir."""
    h = hashlib.sha256()
    for item in items:
        h.update((json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8"))
    return h.hexdigest()


def data_fingerprints(chunk_ids: list[str], texts: list[str]) -> dict:
    if len(chunk_ids) != len(texts):
        raise ValueError(f"ID ve metin sayısı farklı: {len(chunk_ids)} / {len(texts)}")
    return {"num_chunks": len(chunk_ids), "ids_sha256": fingerprint(chunk_ids),
            "data_sha256": fingerprint(zip(chunk_ids, texts))}
