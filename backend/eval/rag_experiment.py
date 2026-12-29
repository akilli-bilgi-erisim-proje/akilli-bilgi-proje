"""Soru-cevap bölümünün cevap doğruluğunu ve kaynak gösterimini 20 soruyla ölçer.

Girdi : data/qrels/rag_questions.jsonl    sorular, doğru cevapları ve cevabın bulunduğu ihaleler
Çıktı : docs/results/rag_answers.json     deney ayarları, sistemin cevapları ve elle verilen puanlar

Kullanım (Ollama açık olmalı, iki indeks de nihai veriyle kurulmuş olmalı):
    uv run python -m backend.eval.rag_experiment run        # soruları sorar, cevapları kaydeder
    uv run python -m backend.eval.rag_experiment grade      # cevapları tek tek gösterir ve puanlarını sorar
    uv run python -m backend.eval.rag_experiment summary    # rapora konacak tabloyu yazdırır

Puanlama kuralı (cevaplar görülmeden önce belirlendi):
    doğruluk  2: doğru cevaptaki bilgilerin hepsi var, yanlış bilgi yok
              1: bir kısmı eksik veya yanında yanlış bilgi var
              0: doğru bilgi hiç yok; cevabı veride olmayan soruda ise bilgi uydurulmuş
    kaynak    1: cevaptaki her bilgi, yanında numarası yazan ihalede var
              0: numara eksik veya yanlış
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from scipy.stats import binomtest

from backend import config
from backend.api.main import MAX_SOURCES, app
from backend.eval.labeling import file_sha256, model_digest, read_jsonl, write_atomic
from backend.rag.generator import NO_ANSWER, SYSTEM_PROMPT

TYPES = {
    "single": "Tek ihale",
    "multiple": "Birden çok ihale",
    "paraphrase": "Farklı kelimelerle",
    "unanswerable": "Cevabı veride yok",
}
WARM_UP = "Su sayacı alımının ihale tarihi nedir?"  # 20 sorudan biri değil
SOURCE_FIELDS = ("doc_id", "title", "institution", "procedure", "tender_date", "ikn")


# --- 1) Soruları sorma ----------------------------------------------------------------------------

def ask(client: TestClient, question: str) -> dict:
    """Soruyu arayüzün kullandığı adrese sorar; cevabı, kaynakları ve geçen süreyi döndürür."""
    start = time.perf_counter()
    response = client.get("/api/ask", params={"q": question})
    seconds = time.perf_counter() - start
    response.raise_for_status()
    first, *texts, last = [json.loads(line) for line in response.text.strip().split("\n")]
    if "error" in last:
        raise SystemExit(last["error"])
    sources = [{field: row[field] for field in SOURCE_FIELDS} for row in first["sources"]]
    return {
        "answer": "".join(line["text"] for line in texts).strip(),
        "sources": sources,
        "cited": [sources[number - 1]["doc_id"] for number in last["cited"]],
        "seconds": round(seconds, 1),
    }


def run(questions_file: Path, output: Path) -> None:
    if output.exists():
        raise SystemExit(f"{output} zaten var. Yeniden sormak içindeki puanları sileceği için durduruldu; "
                         "başka bir deneme için --output ile yeni bir dosya adı verin.")
    questions = read_jsonl(questions_file)
    try:
        with httpx.Client(timeout=30) as ollama:
            digest = model_digest(ollama, config.LLM_MODEL)
    except httpx.HTTPError:
        raise SystemExit("Ollama'ya ulaşılamadı, önce Ollama'yı açın.")
    settings = {
        "model": config.LLM_MODEL, "model_digest": digest, "system_prompt": SYSTEM_PROMPT, "max_sources": MAX_SOURCES,
        "docs_sha256": file_sha256(config.DOCS_FILE), "questions_sha256": file_sha256(questions_file),
    }
    rows = []
    with TestClient(app) as client:  # API'yi ayrı bir terminalde açmadan, gerçek arama motoruyla çalıştırır
        ask(client, WARM_UP)  # Model belleğe yüklenir; bu bekleme ilk sorunun süresine eklenmez.
        for question in questions:
            rows.append({**question, **ask(client, question["question"]), "correct": None, "supported": None})
            print(f"{question['qid']}: {rows[-1]['seconds']} sn")
    save(output, {"settings": settings, "rows": rows})
    print(f"Kaydedildi: {output}")


def save(path: Path, result: dict) -> None:
    write_atomic(path, json.dumps(result, ensure_ascii=False, indent=1) + "\n")


# --- 2) Elle puanlama -----------------------------------------------------------------------------

def grade(path: Path, qid: str | None = None) -> None:
    """Puansız cevapları sırayla sorar. `qid` verilirse yalnızca o cevabı yeniden puanlatır."""
    result = json.loads(path.read_text(encoding="utf-8"))
    rows = [row for row in result["rows"] if (row["qid"] == qid if qid else row["correct"] is None)]
    for row in rows:
        print("\n" + "-" * 80 + f"\n{row['qid']}  {row['question']}")
        print(f"\nDoğru cevap:\n{row['expected']}\n\nSistemin cevabı:\n{row['answer']}\n")
        for number, source in enumerate(row["sources"], start=1):
            print(f"[{number}] " + " | ".join(source[field] or "-" for field in SOURCE_FIELDS[1:]))
        row["correct"] = read_grade("\nDoğruluk (2 tam doğru, 1 kısmen doğru, 0 yanlış): ", ("0", "1", "2"))
        # "Bilgi yok" cevabı kaynak gerektirmez, bu yüzden kaynak puanı sorulmaz.
        row["supported"] = None if row["answer"] == NO_ANSWER else read_grade("Kaynak (1 doğru, 0 eksik veya yanlış): ", ("0", "1"))
        save(path, result)  # Her cevaptan sonra kaydedilir, yarıda bırakılırsa kaldığı yerden devam eder.
    print(f"\n{len(rows)} cevap puanlandı.")


def read_grade(text: str, allowed: tuple[str, ...]) -> int:
    while (value := input(text).strip()) not in allowed:
        print(f"Şunlardan birini yazın: {', '.join(allowed)}")
    return int(value)


# --- 3) Tablo -------------------------------------------------------------------------------------

def matches(row: dict) -> tuple[int, int, int]:
    """Doğru ihalelerden kaçının arandığında bulunduğu, kaçının cevapta kaynak gösterildiği ve toplam sayıları."""
    expected = set(row["doc_ids"])
    return len(expected & {source["doc_id"] for source in row["sources"]}), len(expected & set(row["cited"])), len(expected)


def to_markdown(rows: list[dict]) -> str:
    if missing := [row["qid"] for row in rows if row["correct"] is None]:
        raise SystemExit(f"Puanlanmamış cevaplar var: {', '.join(missing)}")
    lines = ["| Soru türü | Soru | Tam doğru | Kısmen | Yanlış | Kaynağı doğru | İhale bulundu | İhale gösterildi | Süre (sn) |",
             "|---|---|---|---|---|---|---|---|---|"]
    groups = [(name, [row for row in rows if row["type"] == key]) for key, name in TYPES.items()] + [("Toplam", rows)]
    for name, group in groups:
        if not group:
            continue
        correct = [row["correct"] for row in group]
        supported = [row["supported"] for row in group if row["supported"] is not None]
        found, cited, expected = map(sum, zip(*map(matches, group)))
        cells = [name, len(group), correct.count(2), correct.count(1), correct.count(0), share(sum(supported), len(supported)),
                 share(found, expected), share(cited, expected), f"{sum(row['seconds'] for row in group) / len(group):.1f}"]
        lines.append(f"| {' | '.join(map(str, cells))} |")

    full = sum(row["correct"] == 2 for row in rows)
    interval = binomtest(full, len(rows)).proportion_ci(method="wilson")
    lines += ["", f"Tam doğru: {full}/{len(rows)}, %95 güven aralığı (Wilson): %{100 * interval.low:.0f} – %{100 * interval.high:.0f}"]
    for row in rows:
        if row["correct"] < 2 or row["supported"] == 0:
            found, cited, expected = matches(row)
            lines.append(f"- {row['qid']}: doğruluk {row['correct']}, bulunan ihale {share(found, expected)}, "
                         f"gösterilen {share(cited, expected)}. {row['question']}")
    return "\n".join(lines)


def share(part: int, whole: int) -> str:
    return f"{part}/{whole}" if whole else "-"


def main() -> None:
    parser = argparse.ArgumentParser(description="Soru-cevap bölümünü 20 soruyla ölçer.")
    parser.add_argument("step", choices=("run", "grade", "summary"))
    parser.add_argument("--questions", type=Path, default=config.QRELS_DIR / "rag_questions.jsonl")
    parser.add_argument("--output", type=Path, default=config.RESULTS_DIR / "rag_answers.json", help="cevap ve puan dosyası")
    parser.add_argument("--qid", help="grade için: yalnızca bu soruyu yeniden puanla")
    args = parser.parse_args()
    if args.step == "run":
        run(args.questions, args.output)
    elif not args.output.exists():
        raise SystemExit(f"{args.output} bulunamadı, önce run adımını çalıştırın.")
    elif args.step == "grade":
        grade(args.output, args.qid)
    else:
        print(to_markdown(json.loads(args.output.read_text(encoding="utf-8"))["rows"]))


if __name__ == "__main__":
    main()
