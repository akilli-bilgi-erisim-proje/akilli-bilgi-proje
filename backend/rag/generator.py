"""Arama sonuçlarından, kaynak numarası göstererek Türkçe cevap üretir (Ollama)."""
import json
import re
from collections.abc import Iterator

import httpx

from backend import config

NO_ANSWER = "Bu bilgi bulunan ihalelerde yer almıyor."

SYSTEM_PROMPT = f"""Sen kamu ihaleleri hakkındaki soruları cevaplayan bir asistansın.
- Yalnızca verilen kaynaklardaki bilgileri kullan, tahmin yürütme.
- Kullandığın her bilginin sonuna kaynağının numarasını köşeli parantezle yaz, örneğin [1] veya [2][3].
- Soruyla ilgisi olmayan kaynaklardan söz etme.
- Cevap kaynaklarda yoksa yalnızca şunu yaz: {NO_ANSWER}
- Kısa ve Türkçe cevap ver.
- Soruya uyan ihale birden fazlaysa hepsini ayrı satırlarda, tarihiyle ve kaynak numarasıyla yaz."""


def build_messages(question: str, results: list[dict]) -> list[dict]:
    """Soruyu ve numaralı kaynakları modelin beklediği mesaj biçimine getirir."""
    # Metin parçasında tarih ve ihale numarası bulunmadığı için bunlar ayrıca eklenir.
    sources = "\n\n".join(
        f"[{number}] {row['title']}\n"
        f"Kurum: {row['institution']}\n"
        f"İhale tarihi: {row['tender_date'] or 'belirtilmemiş'}\n"
        f"İhale kayıt numarası: {row['ikn'] or 'belirtilmemiş'}\n"
        f"Metin: {row['passage']}"
        for number, row in enumerate(results, start=1)
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Kaynaklar:\n\n{sources}\n\nSoru: {question}"},
    ]


def stream_answer(question: str, results: list[dict], client: httpx.Client | None = None) -> Iterator[str]:
    """Cevabı üretildikçe parça parça döndürür. Kaynak yoksa modeli hiç çağırmaz."""
    if not question.strip():
        raise ValueError("Soru boş olamaz.")
    if not results:
        yield NO_ANSWER
        return
    body = {
        "model": config.LLM_MODEL,
        "messages": build_messages(question, results),
        "stream": True,
        "think": False,
        "options": {"temperature": 0.1},
    }
    # Model belleğe yüklenirken ilk yanıt gecikebilir, bu yüzden bekleme süresi uzun.
    client = client or httpx.Client(timeout=120)
    with client, client.stream("POST", f"{config.OLLAMA_URL}/api/chat", json=body) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line:
                continue
            data = json.loads(line)
            if "error" in data:
                raise RuntimeError(data["error"])
            if text := data.get("message", {}).get("content"):
                yield text


def cited_numbers(answer: str, source_count: int) -> list[int]:
    """Cevapta geçen geçerli kaynak numaralarını ilk geçiş sırasıyla döndürür."""
    numbers = [int(n) for group in re.findall(r"\[([\d,\s]+)\]", answer) for n in re.findall(r"\d+", group)]
    return [n for n in dict.fromkeys(numbers) if 1 <= n <= source_count]
