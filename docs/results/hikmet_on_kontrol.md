# Nihai deney — doğrulanmış ana koşu

Dört ana yöntem ve RRF sabiti koşuları 60 sorgunun tamamında gerçek modelle çalıştırıldı. Derinlik ve alternatif model deneyleri tamamlanınca nihai rapor eklenecek.

27 Aralık dondurulmuş veri: 2.262 ihale, 60 sorgu, 2.443 Gemma3:12b etiketi. Veri, sorgu, etiket havuzu ve dört indeksin SHA-256 denetimleri başarılı. CPU: AMD EPYC 9V74 (bulut Linux), Python 3.12.16, torch 2.16.0+cpu, FAISS 1.16.1, sentence-transformers 6.3.0. 120 test: 119 başarılı, 1 atlandı.

| Eşik | Yöntem | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | İlk 10 etiketsiz |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | bm25 | 0.6300 | 0.4132 | 0.7359 | 0.8940 | 0.61 | 0 |
| 2 | bm25 | 0.3917 | 0.6981 | 0.7359 | 0.8215 | 0.61 | 0 |
| 1 | dense | 0.5917 | 0.3785 | 0.6784 | 0.8751 | 66.97 | 0 |
| 2 | dense | 0.3550 | 0.6649 | 0.6784 | 0.8236 | 66.97 | 0 |
| 1 | hybrid | 0.6567 | 0.4329 | 0.7441 | 0.9194 | 79.47 | 0 |
| 2 | hybrid | 0.3983 | 0.7118 | 0.7441 | 0.8310 | 79.47 | 0 |
| 1 | hybrid_rerank | 0.6900 | 0.4641 | 0.8149 | 0.9486 | 8972.74 | 0 |
| 2 | hybrid_rerank | 0.4383 | 0.7856 | 0.8149 | 0.8944 | 8972.74 | 0 |

## Eşli Wilcoxon, Holm düzeltmesi (NDCG@10)

| A | B | Ort. B−A | Holm p |
| --- | --- | --- | --- |
| bm25 | dense | -0.0576 | 0.274949 |
| bm25 | hybrid | 0.0082 | 0.533523 |
| bm25 | hybrid_rerank | 0.0790 | 0.00109762 |
| dense | hybrid | 0.0657 | 0.0106976 |
| dense | hybrid_rerank | 0.1365 | 1.8199e-06 |
| hybrid | hybrid_rerank | 0.0708 | 0.0027633 |

## RRF sabiti

| k | NDCG@10 | Ortalama ms |
| --- | --- | --- |
| 10 | 0.7452 | 54.32 |
| 30 | 0.7462 | 55.50 |
| 60 | 0.7441 | 79.47 |
| 100 | 0.7444 | 53.96 |

Dört yöntemde etiketsiz ilk 10 sonuç yok. Yeniden sıralama başarıyı artırıyor, ancak CPU maliyeti belirgin. Nihai eşik doğrulamaları ve grafikler tüm varyantlar tamamlanınca üretilecek. İnsan–LLM uyumu ayrı bir değerlendirmedir.
