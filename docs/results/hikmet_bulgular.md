# Ana arama deneylerinin bulguları (Hikmet)

## 6.1.2 / 6.2 — Veri ve deney denetimi

27 Aralık 2026 tarihinde dondurulan 2.262 ihale ve 60 sorgu (20 kelime eşleşmeli, 10 eş anlamlı, 10 ortak kelimesiz, 20 koşullu) kullanıldı. İlk Gemma3:12b havuzundaki 2.443 çift, gerçek CPU koşusunda iki puansız üst sıra çifti (q34/137, q52/1541) bulununca aynı tam model digest’i ve aynı yönergeyle tamamlandı. İlk 2.443 puan ve bütün sıralama/süre ölçümleri değişmedi. Ayrı r2 değerlendirme havuzu 2.445 çift içerir; dağılımı: 1418 ilgisiz (0), 661 kısmen ilgili (1), 366 çok ilgili (2). Veri, sorgu, havuz, qrels, dense indeks ve üç BM25 indeksinin SHA-256 denetimleri başarılı. Her iki eşikte ölçülen ilk 10 sonuçta etiketsiz belge yoktur. Donanım/Ollama sürümü farkı sınırlılık olarak not edilmiştir. Bu denetim etiketlerin insan doğruluğunu kanıtlamaz; geri çağırma yalnızca havuzdaki bilinen ilgili belgeleri esas alır. Orijinal etiket havuzunu kullanan gövdeleme deneyiyle birleştirmeden önce Enes r2 üzerinden metrikleri yeniden hesaplamalıdır.

## Deney ortamı

Bulut Linux CPU ortamı: AMD EPYC 9V74 80-Core Processor; 9 mantıksal işlemci görünür; bellek 10206448 kB; Python 3.12.16. Paketler: numpy 2.5.5, scipy 1.18.1, faiss-cpu 1.16.1, torch 2.16.0+cpu, sentence-transformers 6.3.0. Süreler ilk ısınma ve model yükleme dışındaki sorgu süreleridir; Mac ölçümleriyle doğrudan karşılaştırılmamalıdır. Model revizyonları ve giriş özetleri run_metadata.json içinde mevcuttur.

## 7.1 — Dört yöntemin karşılaştırılması

| Eşik | Yöntem | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | BM25 | 0.6300 | 0.4132 | 0.7359 | 0.8940 | 0.61 | 0.50 |
| 1 | E5/FAISS | 0.5917 | 0.3785 | 0.6784 | 0.8751 | 66.97 | 53.45 |
| 1 | RRF hibrit | 0.6567 | 0.4329 | 0.7441 | 0.9194 | 79.47 | 67.74 |
| 1 | RRF + cross-encoder | 0.6900 | 0.4641 | 0.8149 | 0.9486 | 8972.74 | 8816.92 |
| 2 | BM25 | 0.3917 | 0.6981 | 0.7359 | 0.8215 | 0.61 | 0.50 |
| 2 | E5/FAISS | 0.3550 | 0.6649 | 0.6784 | 0.8236 | 66.97 | 53.45 |
| 2 | RRF hibrit | 0.3983 | 0.7118 | 0.7441 | 0.8310 | 79.47 | 67.74 |
| 2 | RRF + cross-encoder | 0.4383 | 0.7856 | 0.8149 | 0.8944 | 8972.74 | 8816.92 |

En yüksek ortalama NDCG@10 RRF + cross-encoder (0.8149) yöntemindedir. En düşük ortalama sorgu süresi BM25 (0.61 ms) yöntemindedir. İki eşik için NDCG@10, sıralama, süre ve Wilcoxon sonuçları aynıdır; P/R/MRR farklı ilgililik tanımlarıyla hesaplanır. Buradaki NDCG dereceli Gemma etiketlerine dayanır, mutlak bir insan başarısı ölçütü değildir.

![Dört yöntemin karşılaştırılması](hikmet_grafikler/yontemler.svg)

### Eşli Wilcoxon / Holm düzeltmesi

| A | B | Ort. B−A | W | p | Holm p |
| --- | --- | --- | --- | --- | --- |
| BM25 | E5/FAISS | -0.0576 | 570.0000 | 0.1375 | 0.2749 |
| BM25 | RRF hibrit | 0.0082 | 573.0000 | 0.5335 | 0.5335 |
| BM25 | RRF + cross-encoder | 0.0790 | 241.0000 | 0.0002 | 0.0011 |
| E5/FAISS | RRF hibrit | 0.0657 | 369.0000 | 0.0036 | 0.0107 |
| E5/FAISS | RRF + cross-encoder | 0.1365 | 137.0000 | 0.0000 | 0.0000 |
| RRF hibrit | RRF + cross-encoder | 0.0708 | 301.0000 | 0.0007 | 0.0028 |

Holm sonrası p < 0,05 olan 4 karşılaştırma vardır: BM25–RRF + cross-encoder, E5/FAISS–RRF hibrit, E5/FAISS–RRF + cross-encoder, RRF hibrit–RRF + cross-encoder. Ortalama fark ve süre de birlikte yorumlanmalıdır.

### Sorgu türleri

| Tür | BM25 | E5 | RRF | RRF + cross-encoder |
| --- | --- | --- | --- | --- |
| lexical | 0.8614 | 0.8159 | 0.8667 | 0.9111 |
| semantic | 0.5063 | 0.4503 | 0.5223 | 0.6467 |
| synonym | 0.6898 | 0.6304 | 0.6838 | 0.8005 |
| no_overlap | 0.3228 | 0.2701 | 0.3607 | 0.4928 |
| constrained | 0.8401 | 0.7689 | 0.8433 | 0.8869 |

- Kelime eşleşmeli: en yüksek NDCG@10 RRF + cross-encoder (0.9111).
- Anlamsal: en yüksek NDCG@10 RRF + cross-encoder (0.6467).
- Eş anlamlı: en yüksek NDCG@10 RRF + cross-encoder (0.8005).
- Ortak kelimesiz: en yüksek NDCG@10 RRF + cross-encoder (0.4928).
- Koşullu: en yüksek NDCG@10 RRF + cross-encoder (0.8869).

Eş anlamlı ve ortak kelimesiz gruplar yalnızca 10’ar sorgu içerdiğinden sonuçlar betimseldir.

![Sorgu türleri](hikmet_grafikler/sorgu_turleri.svg)

## 7.2 — Parametre ve model deneyleri

### RRF sabiti

| Ayar | NDCG@10 | Ort. ms | Medyan ms |
| --- | --- | --- | --- |
| 10 | 0.7452 | 54.32 | 53.41 |
| 30 | 0.7462 | 55.50 | 53.64 |
| 60 | 0.7441 | 79.47 | 67.74 |
| 100 | 0.7444 | 53.96 | 51.62 |

Bu taramada en yüksek ortalama NDCG@10: 30 (0.7462). Bu ayarlar aynı test setinde karşılaştırılmıştır; ayrı doğrulama seti olmadığı için sonradan en iyi ayarın seçilmesi keşifsel olarak değerlendirilmelidir.

![Grafik](hikmet_grafikler/rrf_k.svg)


### Yeniden sıralama derinliği

| Ayar | NDCG@10 | Ort. ms | Medyan ms |
| --- | --- | --- | --- |
| 10 | 0.7651 | 2938.64 | 2933.16 |
| 20 | 0.8064 | 6317.22 | 6177.24 |
| 30 | 0.8149 | 8972.74 | 8816.92 |
| 50 | 0.8143 | 14472.22 | 14176.92 |

Bu taramada en yüksek ortalama NDCG@10: 30 (0.8149). Bu ayarlar aynı test setinde karşılaştırılmıştır; ayrı doğrulama seti olmadığı için sonradan en iyi ayarın seçilmesi keşifsel olarak değerlendirilmelidir.

![Grafik](hikmet_grafikler/rerank_derinligi.svg)


### Yeniden sıralama modeli

| Ayar | NDCG@10 | Ort. ms | Medyan ms |
| --- | --- | --- | --- |
| BAAI/bge-reranker-v2-m3 | 0.8149 | 8972.74 | 8816.92 |
| cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 | 0.7316 | 853.57 | 828.42 |

Bu taramada en yüksek ortalama NDCG@10: BAAI/bge-reranker-v2-m3 (0.8149). Bu ayarlar aynı test setinde karşılaştırılmıştır; ayrı doğrulama seti olmadığı için sonradan en iyi ayarın seçilmesi keşifsel olarak değerlendirilmelidir.

![Grafik](hikmet_grafikler/rerank_modeli.svg)


## 8.2 — Sorgu bazında hata analizi

- Hibrit yöntemin tekil yöntemden geride kaldığı örnek: q29, “kesintisiz güç kaynağı batarya alımı”: BM25 0.7506, E5/FAISS 0.0418, RRF hibrit 0.4408, RRF + cross-encoder 0.8230. RRF, bir yöntemde güçlü olan tekil eşleşmenin sırasını diğer listenin desteği zayıfsa düşürebilir.
- Dört yöntemin en iyi NDCG değerinin en düşük olduğu örnek: q30, “cenazeler için sentetik sanduka”: BM25 0.0000, E5/FAISS 0.0000, RRF hibrit 0.0000, RRF + cross-encoder 0.0000. Düşük değerler kısa belge içeriği, belirsiz sorgu veya havuz etiketleri gibi nedenlerden kaynaklanabilir; sebep ek inceleme olmadan kesinleştirilmez.

## Çıktılar
- [Eşik 1 tabloları](hikmet_threshold_1.md) ve [eşik 2 tabloları](hikmet_threshold_2.md).
- [Eşik 1 ham ölçümler](hikmet_final/threshold_1/per_query.csv) ve [eşik 2 ham ölçümler](hikmet_final/threshold_2/per_query.csv).
- [Eşik 1 çalışma kaydı](hikmet_final/threshold_1/run_metadata.json).
- [Ek etiketlerin kaynağı ve SHA-256 kayıtları](hikmet_qrels_r2/supplemental_provenance.json).
- İnsan–LLM uyumu ayrı deneydir; bu belge o deney için bağımsız insan puanlaması iddiası içermez.
