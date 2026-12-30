# Nihai deney — çalışma kaydı (ara durum)

Bu dosya tamamlanmamış deneyin doğrulanmış ara ölçümlerini içerir; **nihai sonuç değildir**.

27 Aralık dondurulmuş veri: 2.262 ihale, 60 sorgu, 2.443 Gemma3:12b etiketi. Veri, sorgu, etiket havuzu ve dört indeksin SHA-256 denetimleri başarılı. Model revizyonları havuzdan alınmıştır. CPU: AMD EPYC 9V74 (bulut Linux), Python 3.12.16, torch 2.16.0+cpu, FAISS 1.16.1, sentence-transformers 6.3.0. 120 test: 119 başarılı, 1 atlandı.

| Eşik | Yöntem | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | İlk 10 etiketsiz |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | bm25 | 0.6300 | 0.4132 | 0.7359 | 0.8940 | 0.61 | 0 |
| 2 | bm25 | 0.3917 | 0.6981 | 0.7359 | 0.8215 | 0.61 | 0 |
| 1 | dense | 0.5917 | 0.3785 | 0.6784 | 0.8751 | 66.97 | 0 |
| 2 | dense | 0.3550 | 0.6649 | 0.6784 | 0.8236 | 66.97 | 0 |
| 1 | hybrid | 0.6567 | 0.4329 | 0.7441 | 0.9194 | 79.47 | 0 |
| 2 | hybrid | 0.3983 | 0.7118 | 0.7441 | 0.8310 | 79.47 | 0 |

Cross-encoder ve parametre taramalarının tamamlanması, iki eşik için resmi labeling check, rapor tabloları ve grafik üretimi beklenmektedir. Tamamlanınca bu kayıt nihai sonuçlarla değiştirilecektir. İnsan–LLM uyumu bu deneyden ayrı bir değerlendirmedir.
