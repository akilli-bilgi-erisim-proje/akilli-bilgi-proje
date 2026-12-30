"""İnsanların ve LLM'in ilgililik puanlarının (0, 1, 2) uyumunu Cohen's kappa ile ölçer.

Girdi : data/qrels/qrels.json        LLM puanları: {"q01": {"6177": 2}}
        data/qrels/human/<ad>.csv    her kişinin puanları, sütunlar: qid, doc_id, grade
Çıktı : rapora konabilecek tablolar (ekranda) ve docs/results/agreement.json

Kullanım:
    uv run python -m backend.eval.agreement
"""
from __future__ import annotations

import argparse
import csv
import json
from itertools import combinations
from pathlib import Path
from statistics import median_low

import numpy as np

from backend import config

GRADES = (0, 1, 2)  # ilgisiz, kısmen ilgili, çok ilgili
COMMON = "ortak insan puanı"
Grades = dict[tuple[str, str], int]  # (qid, doc_id) -> puan


def load_grades(path: Path) -> Grades:
    """Puanları JSON veya CSV dosyasından okur; boş, geçersiz veya yinelenen puanda hata verir."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        if path.suffix == ".json":
            rows = [(qid, doc_id, grade) for qid, labels in json.load(file).items() for doc_id, grade in labels.items()]
        else:
            # Excel ve Numbers, Türkçe ayarda sütunları noktalı virgülle ayırır.
            delimiter = ";" if ";" in file.readline() else ","
            file.seek(0)
            reader = csv.DictReader(file, delimiter=delimiter)
            if not {"qid", "doc_id", "grade"} <= set(reader.fieldnames or ()):
                raise ValueError(f"{path.name}: qid, doc_id ve grade sütunları gerekli")
            rows = [(row["qid"], row["doc_id"], row["grade"]) for row in reader if row["qid"]]
    grades: Grades = {}
    for qid, doc_id, grade in rows:
        pair, value = (qid.strip(), doc_id.strip()), str(grade).strip()
        if value not in ("0", "1", "2"):
            raise ValueError(f"{path.name}: {pair} puanı 0, 1 veya 2 olmalı, gelen: {value!r}")
        if pair in grades:
            raise ValueError(f"{path.name}: {pair} iki kez puanlanmış")
        grades[pair] = int(value)
    if not grades:
        raise ValueError(f"{path.name}: hiç puan yok")
    return grades


def confusion(a: list[int], b: list[int]) -> np.ndarray:
    """Satırda birinci, sütunda ikinci tarafın puanı olacak şekilde 3x3 sayım tablosu."""
    table = np.zeros((len(GRADES), len(GRADES)), dtype=int)
    np.add.at(table, (a, b), 1)
    return table


def cohen_kappa(a: list[int], b: list[int], *, weighted: bool = False) -> float:
    """İki tarafın uyumu, şansla beklenen uyum çıkarılarak: 1 tam uyum, 0 şans düzeyi.

    Ağırlıklı kappa farkın karesi kadar ceza verir: 0-2 ayrılığı, 0-1 ayrılığından dört kat ağırdır.
    İki taraf da bütün çiftlere aynı tek puanı verdiyse hesaplanamaz ve nan döner.
    """
    table = confusion(a, b)
    expected = np.outer(table.sum(axis=1), table.sum(axis=0)) / table.sum()
    difference = np.subtract.outer(GRADES, GRADES)
    penalty = difference**2 if weighted else difference != 0
    by_chance = (penalty * expected).sum()
    return float(1 - (penalty * table).sum() / by_chance) if by_chance else float("nan")


def confidence_interval(a: list[int], b: list[int], *, samples: int = 2000, seed: int = 0) -> tuple[float, float]:
    """Ağırlıklı kappa'nın %95 güven aralığı (bootstrap).

    Çiftler rastgele yeniden seçilip kappa her seferinde yeniden hesaplanır; sonuçların ortadaki %95'i
    alınır. Çiftler birbirinden bağımsız sayılır. Sabit seed sayesinde sonuç her çalıştırmada aynıdır.
    """
    if np.isnan(cohen_kappa(a, b, weighted=True)):
        return float("nan"), float("nan")
    a, b = np.asarray(a), np.asarray(b)
    picks = np.random.default_rng(seed).integers(len(a), size=(samples, len(a)))
    low, high = np.nanpercentile([cohen_kappa(a[p], b[p], weighted=True) for p in picks], [2.5, 97.5])
    return float(low), float(high)


def compare(name_a: str, a: Grades, name_b: str, b: Grades, pairs: list[tuple[str, str]]) -> dict:
    x, y = [a[pair] for pair in pairs], [b[pair] for pair in pairs]
    low, high = confidence_interval(x, y)
    return {
        "a": name_a, "b": name_b, "pairs": len(pairs),
        "same_grade": sum(i == j for i, j in zip(x, y)) / len(pairs),
        "kappa": cohen_kappa(x, y), "weighted_kappa": cohen_kappa(x, y, weighted=True),
        "ci95_low": low, "ci95_high": high,
    }


def analyze(llm: Grades, humans: dict[str, Grades]) -> dict:
    """LLM'i ortak insan puanıyla, ardından bütün puanlayanları ikişer ikişer karşılaştırır."""
    pairs = sorted(next(iter(humans.values())))
    for name, grades in humans.items():
        if different := set(grades) ^ set(pairs):
            raise ValueError(f"{name}: puanladığı çiftler diğerleriyle aynı değil, fark {len(different)} çift")
    if missing := [pair for pair in pairs if pair not in llm]:
        raise ValueError(f"LLM'in puanlamadığı {len(missing)} çift var, ilki: {missing[0]}")
    # Üç kişinin ortancası: en az ikisi aynı puanı verdiyse o puan, üçü de farklıysa 1.
    common = {pair: median_low([grades[pair] for grades in humans.values()]) for pair in pairs}
    raters = {"LLM": llm, **humans}

    def against_llm(grades: Grades) -> list[list[int]]:
        return confusion([grades[pair] for pair in pairs], [llm[pair] for pair in pairs]).tolist()

    return {
        "comparisons": [compare("LLM", llm, COMMON, common, pairs)]
        + [compare(a, raters[a], b, raters[b], pairs) for a, b in combinations(raters, 2)],
        "confusion": against_llm(common),
        "confusion_by_member": {name: against_llm(grades) for name, grades in humans.items()},
    }


def to_markdown(result: dict) -> str:
    lines = ["| Karşılaştırma | Çift | Aynı puan | Kappa | Ağırlıklı kappa | %95 güven aralığı |",
             "|---|---|---|---|---|---|"]
    for row in result["comparisons"]:
        lines.append(f"| {row['a']} – {row['b']} | {row['pairs']} | %{100 * row['same_grade']:.0f} | {row['kappa']:.2f} "
                     f"| {row['weighted_kappa']:.2f} | {row['ci95_low']:.2f} – {row['ci95_high']:.2f} |")
    lines += ["", "| Ortak insan puanı ↓ LLM puanı → | 0 | 1 | 2 |", "|---|---|---|---|"]
    lines += [f"| {grade} | {' | '.join(map(str, row))} |" for grade, row in zip(GRADES, result["confusion"])]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="İnsan ve LLM puanlarının uyumunu ölçer.")
    parser.add_argument("--llm", type=Path, default=config.QRELS_DIR / "qrels.json")
    parser.add_argument("--human-dir", type=Path, default=config.QRELS_DIR / "human")
    parser.add_argument("--output", type=Path, default=config.RESULTS_DIR / "agreement.json")
    args = parser.parse_args()

    files = sorted(args.human_dir.glob("*.csv"))
    if not files:
        raise SystemExit(f"Puan dosyası bulunamadı: {args.human_dir}")
    result = analyze(load_grades(args.llm), {file.stem: load_grades(file) for file in files})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(to_markdown(result))
    print(f"\nKaydedildi: {args.output}")


if __name__ == "__main__":
    main()
