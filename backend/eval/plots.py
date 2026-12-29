"""Deney sonuçlarından rapordaki grafikleri çizer.

Girdi : run_experiments çıktısının klasörü (per_query.csv, summary.csv, wilcoxon.csv, run_metadata.json)
Çıktı : docs/results/grafikler
        yontemler.png           dört yöntemin NDCG@10 değeri ve sorgu süresi
        sorgu_turleri.png       dört yöntemin NDCG@10 değeri, sorgu türlerine göre
        rerank_modeli.png       iki yeniden sıralama modelinin NDCG@10 değeri ve süresi
        rrf_k.png               RRF sabitinin (k) etkisi
        rerank_derinligi.png    yeniden sıralanan ihale sayısının etkisi

Klasörü önce report_tables denetler: geliştirme verisiyle yapılmış, eksik veya sonradan
değiştirilmiş bir deneyden grafik çizilmez. Grafikler ve rapor tabloları aynı sayıları kullanır.

Kullanım:
    uv run python -m backend.eval.plots --run-dir <deney klasörü>
"""
from __future__ import annotations

import argparse
import csv
from math import ceil, floor, log10
from pathlib import Path

import numpy as np
from matplotlib import rc_context
from matplotlib.axes import Axes
from matplotlib.figure import Figure  # pyplot yerine: pencere açmadan doğrudan dosyaya çizer
from matplotlib.patheffects import withStroke

from backend import config
from backend.eval.report_tables import load_verified_run

METHODS = {"bm25": "BM25", "dense": "Anlamsal", "hybrid": "Hibrit (RRF)", "hybrid_rerank": "Hibrit + rerank"}
QUERY_TYPES = {"lexical": "Kelime eşleşmeli", "synonym": "Eş anlamlı", "no_overlap": "Ortak kelimesiz",
               "constrained": "Koşullu"}
NDCG, TIME = "ndcg_at_10", "median_latency_ms"  # summary.csv sütunları
TITLES = {NDCG: "NDCG@10", TIME: "Ortanca sorgu süresi"}
NDCG_TICKS = ((0, 0.5, 1), ("0", "0,5", "1"))

BLUE, INK, GRAY = "#257de0", "#191919", "#666666"
STYLE = {
    "font.size": 9, "axes.titlesize": 9, "text.color": INK, "axes.labelcolor": GRAY, "xtick.color": GRAY,
    "ytick.color": GRAY, "xtick.major.size": 0, "ytick.major.size": 0, "axes.edgecolor": "#c2c2c2",
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "axes.axisbelow": True, "grid.color": "#e7e7e7",
}


def mean_interval(values: list[float], *, samples: int = 2000, seed: int = 0) -> tuple[float, float]:
    """Ortalamanın %95 güven aralığı (bootstrap).

    Sorgular rastgele yeniden seçilip ortalama her seferinde yeniden hesaplanır; sonuçların ortadaki
    %95'i alınır. Sabit seed sayesinde sonuç her çalıştırmada aynıdır. Yöntemler aynı sorgularda ölçüldüğü
    için iki aralığın çakışması tek başına "fark yok" demek değildir; farklar wilcoxon.csv ile sınanır.
    """
    picks = np.random.default_rng(seed).choice(values, size=(samples, len(values)))
    low, high = np.percentile(picks.mean(axis=1), [2.5, 97.5])
    return float(low), float(high)


def load_run(run_dir: Path) -> list[dict]:
    """Deneyi denetleyip özet satırlarını okur, her satıra NDCG@10'un güven aralığını ekler."""
    _, summary, _ = load_verified_run(run_dir)
    with (run_dir / "per_query.csv").open(encoding="utf-8", newline="") as file:
        queries = list(csv.DictReader(file))
    for row in summary:
        row["ci95"] = mean_interval([float(q[NDCG]) for q in queries if q["name"] == row["name"]
                                     and row["query_group"] in ("all", q["type"], q["subtype"])])
    return summary


def select(summary: list[dict], family: str, group: str = "all") -> list[dict]:
    return [row for row in summary if row["family"] == family and row["query_group"] == group]


def format_ndcg(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def format_time(ms: float) -> str:
    """Bir saniyenin altını ms, üstünü sn olarak yazar: 1,4 ms, 42 ms, 2,1 sn."""
    value, unit = (ms, "ms") if ms < 1000 else (ms / 1000, "sn")
    text = f"{value:.1f}" if value < 10 else f"{value:.0f}"
    return f"{text.removesuffix('.0').replace('.', ',')} {unit}"


FORMAT = {NDCG: format_ndcg, TIME: format_time}


def label_points(ax: Axes, x: list[float], y: list[float], texts: list[str], *, shift: int = 0) -> None:
    """Değerleri noktaların üstüne yazar; beyaz çerçeve, yazıyı arkadaki çizgilerden ayırır."""
    for point, text in zip(zip(x, y), texts):
        ax.annotate(text, point, xytext=(shift, 6), textcoords="offset points", ha="center",
                    path_effects=[withStroke(linewidth=3, foreground="white")])


def draw_rows(ax: Axes, rows: list[dict], metric: str) -> None:
    """Her satırda bir yöntem: nokta değeri, NDCG'deki çizgi %95 güven aralığını gösterir."""
    x, y = [row[metric] for row in rows], list(range(len(rows)))
    if metric == NDCG:
        ax.hlines(y, *zip(*(row["ci95"] for row in rows)), color=BLUE, alpha=0.4, linewidth=3)
        ax.set_xticks(*NDCG_TICKS)
        ax.set_xlim(0, 1)
    else:  # Süreler arasında yüzlerce kat fark olduğu için eksen logaritmiktir.
        ax.set(xscale="log", xlim=(10 ** floor(log10(min(x))), 10 ** ceil(log10(max(x) * 1.01))))
        ax.minorticks_off()
        ax.xaxis.set_major_formatter(lambda ms, _: format_time(ms))
    ax.plot(x, y, "o", color=BLUE, clip_on=False)
    label_points(ax, x, y, [FORMAT[metric](value) for value in x])
    ax.set_ylim(len(rows) - 0.5, -0.7)  # İlk yöntem en üstte.


def rows_figure(panels: list[tuple[str, list[dict], str]], names: list[str]) -> Figure:
    """Yan yana paneller (başlık, satırlar, ölçüm). Aynı satır bütün panellerde aynı yöntemdir."""
    figure = Figure(figsize=(7, 0.9 + 0.36 * len(names)), layout="constrained")
    figure.get_layout_engine().set(wspace=0.06)
    axes = figure.subplots(1, len(panels), sharey=True)
    for ax, (title, rows, metric) in zip(axes, panels):
        draw_rows(ax, rows, metric)
        ax.set_title(title)
    axes[0].set_yticks(range(len(names)), names, color=INK)
    note = "NDCG@10: nokta ortalama, çizgi %95 güven aralığı"
    if TIME in [metric for _, _, metric in panels]:
        note += ". Süre ekseni logaritmik"
    figure.supxlabel(note, fontsize=8, color=GRAY)
    return figure


def setting_figure(rows: list[dict], setting: str, label: str, used: int, metrics: list[str]) -> Figure:
    """Bir ayarın değişen değerlerine göre ölçümler; eksenler sıfırdan başlar ki küçük farklar büyük görünmesin."""
    figure = Figure(figsize=(3.5 * len(metrics), 2.6), layout="constrained")
    x = [row[setting] for row in rows]
    for ax, metric in zip(figure.subplots(1, len(metrics), squeeze=False)[0], metrics):
        y = [row[metric] for row in rows]
        ax.plot(x, y, color=BLUE)
        ax.scatter(x, y, s=40, facecolor=[BLUE if value == used else "white" for value in x], edgecolor=BLUE, zorder=3)
        label_points(ax, x, y, [FORMAT[metric](value) for value in y], shift=-9)  # Yükselen çizgiye değmesin.
        if metric == NDCG:
            ax.set_yticks(*NDCG_TICKS)
        else:
            ax.yaxis.set_major_formatter(lambda ms, _: format_time(ms))
        ax.set(title=TITLES[metric], xlabel=label, xticks=x, ylim=(0, 1.15 * (1 if metric == NDCG else max(y))))
        ax.margins(x=0.25)  # İlk değer eksendeki sayıya yapışmasın.
    figure.supxlabel("Dolu nokta: ana karşılaştırmada kullanılan ayar", fontsize=8, color=GRAY)
    return figure


def draw_all(summary: list[dict]) -> dict[str, Figure]:
    """Dosya adı -> grafik."""
    main, models = select(summary, "main"), select(summary, "reranker_model")
    methods = [METHODS[row["mode"]] for row in main]
    by_type = [(kind, select(summary, "main", kind)) for kind in QUERY_TYPES]
    used = main[-1]  # hybrid_rerank: ana karşılaştırmadaki RRF sabiti ve yeniden sıralama derinliği
    return {
        "yontemler": rows_figure([(TITLES[metric], main, metric) for metric in (NDCG, TIME)], methods),
        "sorgu_turleri": rows_figure(
            [(f"{QUERY_TYPES[kind]}\n({rows[0]['n']} sorgu)", rows, NDCG) for kind, rows in by_type], methods),
        "rerank_modeli": rows_figure([(TITLES[metric], models, metric) for metric in (NDCG, TIME)],
                                     [row["reranker_model"].split("/")[-1] for row in models]),
        "rrf_k": setting_figure(select(summary, "rrf_k"), "rrf_k", "RRF sabiti (k)", used["rrf_k"], [NDCG]),
        "rerank_derinligi": setting_figure(select(summary, "rerank_depth"), "rerank_depth",
                                           "Yeniden sıralanan ihale sayısı", used["rerank_depth"], [NDCG, TIME]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Deney sonuçlarından rapor grafiklerini çizer.")
    parser.add_argument("--run-dir", type=Path, required=True, help="run_experiments çıktısının klasörü")
    parser.add_argument("--output-dir", type=Path, default=config.RESULTS_DIR / "grafikler")
    args = parser.parse_args()

    summary = load_run(args.run_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with rc_context(STYLE):
        figures = draw_all(summary)
        for name, figure in figures.items():
            figure.savefig(args.output_dir / f"{name}.png", dpi=200)
    print(f"{len(figures)} grafik kaydedildi: {args.output_dir}")


if __name__ == "__main__":
    main()
