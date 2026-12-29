# Nihai arama deneyini çalıştırma (Hikmet)

Bu akışta gerçek qrels ve dondurulmuş 60 sorgu zorunludur. 27 Aralık
2026 verisini yeniden indirmeyin; indeksler havuz ile aynı dosyalardan
kurulmuş olmalıdır. Model revizyonları havuz dosyasından alınır; yeni model
veya parametre eklenmez. Gerçek sonuçlar oluşana kadar rapora sayı yazılmaz.

## Hazırlık

- Enes'in `data/qrels/pool.json`, `qrels.json`, `qrels_info.json` dosyaları,
  ortak `queries.jsonl` ve üç BM25/dense indeksinin aynı sürümü gerekir.
- Kör puanlama tamamlanana kadar Hikmet'in çalışma kopyasında model
  puanlarını görüntülemeyin; yalnızca kendisine verilen CSV'yi doldurun.
- README kurulumunu uygulayın. Model indirme ve gerçek Windows kurulumu
  bu çalışma ortamında doğrulanmamıştır.

## Tek koşu, iki eşik

Aşağıdaki komut macOS/Linux Bash içindir. İki modelin de tam revizyonu
doğrudan aynı havuzdan okunur. Windows PowerShell'de aynı CLI seçenekleri
tek satırda çalıştırılabilir; REV_A ve REV_B yerine havuzdaki gerçek
revizyonlar yazılır. Eşik 2 için arama modelleri tekrar çalıştırılmaz.

```bash
REV_A=$(uv run python -c 'import json; print(json.load(open("data/qrels/pool.json"))["reranker_revisions"]["BAAI/bge-reranker-v2-m3"])')
REV_B=$(uv run python -c 'import json; print(json.load(open("data/qrels/pool.json"))["reranker_revisions"]["cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"])')
uv run python -m backend.eval.run_experiments \
  --docs data/processed/docs.jsonl --chunks data/processed/chunks.jsonl \
  --dataset-manifest data/processed/dataset_manifest.json \
  --queries data/qrels/queries.jsonl --qrels data/qrels/qrels.json \
  --bm25-index data/index/bm25_snowball --dense-index data/index/dense_e5 \
  --reranker "BAAI/bge-reranker-v2-m3@$REV_A" \
  --reranker "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@$REV_B" \
  --both-thresholds --output-dir docs/results/hikmet_final --device cpu
```

Çıktı klasörü önceden var olmamalıdır. `threshold_1` ve `threshold_2`
alt klasörlerinde per_query.csv, summary.csv, wilcoxon.csv ve run_metadata.json
bulunur. Sıralamalar, süreler, dereceli NDCG@10 ve Wilcoxon aynıdır.
Precision, recall, MRR ve bilinen ilgili ilan sayısı eşiğe göre hesaplanır.
Ölçüm kesmelerinde puansız ilan varsa bu mod sonuç yazmaz.

## Sonuçları doğrulama ve rapora aktarma

```bash
uv run python -m backend.eval.labeling check --results docs/results/hikmet_final/threshold_1
uv run python -m backend.eval.labeling check --results docs/results/hikmet_final/threshold_2
uv run python -m backend.eval.report_tables --run-dir docs/results/hikmet_final/threshold_1 --output docs/results/hikmet_threshold_1.md
uv run python -m backend.eval.report_tables --run-dir docs/results/hikmet_final/threshold_2 --output docs/results/hikmet_threshold_2.md
```

Her iki kontrol de başarılı olmadan rapora sonuç aktarılmaz. Efe'ye bu
iki çıktı klasörü ile rapor tabloları gönderilir. Raporun nihai yorumu
gerçek deney çıktıları, donanım, etiket dağılımı ve kapsam sınırlılığı
üzerinden yapılır. Bu yardımcı akış AI desteğiyle geliştirilmiştir.
