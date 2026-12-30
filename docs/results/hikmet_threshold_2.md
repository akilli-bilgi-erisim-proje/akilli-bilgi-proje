# TenderAI — Nihai deneyden üretilen tablolar
Bu tablolar kayıtlı per-query sonuçlarıyla yeniden karşılaştırıldı; veri ve model kurulumunun doğruluğuna ilişkin bağımsız bir yeni deney değildir.
- Veri sürümü: izmir-final-20261227-r1; 2262 ilan, 2262 parça.
- Korpus SHA-256: `882f592dd486420ff05c3d2ec668868d0cffea89e399ede9b086ed019156c9d4`
- E5: intfloat/multilingual-e5-base (d128750597153bb5987e10b1c3493a34e5a4502a)
- Cihaz: cpu; Python 3.12.16.
- İkili uygunluk eşiği: 2; süreler model yükleme hariç.
Model revizyonları deney kaydında belirtilmiştir.

## Ana karşılaştırma — all (n=60)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 60 | 0.3917 | 0.6981 | 0.7359 | 0.8215 | 0.61 | 0.50 | 3 | 0.00 |
| dense | 60 | 0.3550 | 0.6649 | 0.6784 | 0.8236 | 66.97 | 53.45 | 3 | 0.00 |
| hybrid | 60 | 0.3983 | 0.7118 | 0.7441 | 0.8310 | 79.47 | 67.74 | 3 | 0.00 |
| hybrid_rerank | 60 | 0.4383 | 0.7856 | 0.8149 | 0.8944 | 8972.74 | 8816.92 | 3 | 0.00 |

## Ana karşılaştırma — lexical (n=20)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 20 | 0.4950 | 0.8624 | 0.8614 | 0.9417 | 0.50 | 0.43 | 0 | 0.00 |
| dense | 20 | 0.4700 | 0.8259 | 0.8159 | 0.9667 | 52.44 | 47.31 | 0 | 0.00 |
| hybrid | 20 | 0.5000 | 0.8728 | 0.8667 | 0.9500 | 87.41 | 67.55 | 0 | 0.00 |
| hybrid_rerank | 20 | 0.5300 | 0.8948 | 0.9111 | 1.0000 | 8829.20 | 8570.34 | 0 | 0.00 |

## Ana karşılaştırma — semantic (n=20)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 20 | 0.1900 | 0.4743 | 0.5063 | 0.5479 | 0.54 | 0.33 | 3 | 0.00 |
| dense | 20 | 0.1850 | 0.4878 | 0.4503 | 0.5042 | 57.00 | 46.74 | 3 | 0.00 |
| hybrid | 20 | 0.2100 | 0.5295 | 0.5223 | 0.5431 | 74.59 | 66.06 | 3 | 0.00 |
| hybrid_rerank | 20 | 0.2500 | 0.6494 | 0.6467 | 0.6833 | 9210.43 | 8966.14 | 3 | 0.00 |

## Ana karşılaştırma — synonym (n=10)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 10 | 0.3300 | 0.7286 | 0.6898 | 0.9000 | 0.88 | 0.58 | 0 | 0.00 |
| dense | 10 | 0.3100 | 0.5756 | 0.6304 | 0.7250 | 55.71 | 46.52 | 0 | 0.00 |
| hybrid | 10 | 0.3700 | 0.7589 | 0.6838 | 0.7750 | 77.47 | 66.06 | 0 | 0.00 |
| hybrid_rerank | 10 | 0.4200 | 0.7988 | 0.8005 | 0.8500 | 8819.58 | 8738.43 | 0 | 0.00 |

## Ana karşılaştırma — no_overlap (n=10)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 10 | 0.0500 | 0.2200 | 0.3228 | 0.1958 | 0.19 | 0.17 | 3 | 0.00 |
| dense | 10 | 0.0600 | 0.4000 | 0.2701 | 0.2833 | 58.29 | 52.48 | 3 | 0.00 |
| hybrid | 10 | 0.0500 | 0.3000 | 0.3607 | 0.3111 | 71.70 | 66.05 | 3 | 0.00 |
| hybrid_rerank | 10 | 0.0800 | 0.5000 | 0.4928 | 0.5167 | 9601.28 | 9401.72 | 3 | 0.00 |

## Ana karşılaştırma — constrained (n=20)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 20 | 0.4900 | 0.7576 | 0.8401 | 0.9750 | 0.80 | 0.58 | 0 | 0.00 |
| dense | 20 | 0.4100 | 0.6810 | 0.7689 | 1.0000 | 91.48 | 72.79 | 0 | 0.00 |
| hybrid | 20 | 0.4850 | 0.7333 | 0.8433 | 1.0000 | 76.40 | 70.29 | 0 | 0.00 |
| hybrid_rerank | 20 | 0.5350 | 0.8125 | 0.8869 | 1.0000 | 8878.60 | 8716.07 | 0 | 0.00 |

## RRF k
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| k=10 | 60 | 0.4033 | 0.7438 | 0.7452 | 0.8458 | 54.32 | 53.41 | 3 | 0.00 |
| k=30 | 60 | 0.3967 | 0.7261 | 0.7462 | 0.8332 | 55.50 | 53.64 | 3 | 0.00 |
| k=60 | 60 | 0.3983 | 0.7118 | 0.7441 | 0.8310 | 79.47 | 67.74 | 3 | 0.00 |
| k=100 | 60 | 0.3983 | 0.7118 | 0.7444 | 0.8310 | 53.96 | 51.62 | 3 | 0.00 |

## Yeniden sıralama derinliği
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| derinlik=10 | 60 | 0.3983 | 0.7118 | 0.7651 | 0.8639 | 2938.64 | 2933.16 | 3 | 0.00 |
| derinlik=20 | 60 | 0.4367 | 0.7653 | 0.8064 | 0.8972 | 6317.22 | 6177.24 | 3 | 0.00 |
| derinlik=30 | 60 | 0.4383 | 0.7856 | 0.8149 | 0.8944 | 8972.74 | 8816.92 | 3 | 0.00 |
| derinlik=50 | 60 | 0.4450 | 0.8049 | 0.8143 | 0.8944 | 14472.22 | 14176.92 | 3 | 0.00 |

## Reranker modeli
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e | 60 | 0.4383 | 0.7856 | 0.8149 | 0.8944 | 8972.74 | 8816.92 | 3 | 0.00 |
| cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@1427fd652930e4ba29e8149678df786c240d8825 | 60 | 0.4050 | 0.7124 | 0.7316 | 0.8215 | 853.57 | 828.42 | 3 | 0.00 |

## Eşli Wilcoxon (NDCG@10)
| A | B | n | Sıfır olmayan çift | Ort. B−A | W | p | Holm p | Not |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | dense | 60 | 54 | -0.0576 | 570 | 0.1375 | 0.2749 |  |
| bm25 | hybrid | 60 | 50 | 0.0082 | 573 | 0.5335 | 0.5335 |  |
| bm25 | hybrid_rerank | 60 | 49 | 0.0790 | 241 | 0.0002195 | 0.001098 |  |
| dense | hybrid | 60 | 52 | 0.0657 | 369 | 0.003566 | 0.0107 |  |
| dense | hybrid_rerank | 60 | 53 | 0.1365 | 137 | 3.033e-07 | 1.82e-06 |  |
| hybrid | hybrid_rerank | 60 | 51 | 0.0708 | 301 | 0.0006908 | 0.002763 |  |

Alt grup tabloları betimseldir. Skor farkları pratik önem ve etiketsiz aday kapsamı ile birlikte yorumlanmalıdır.
Test setinde sonradan parametre seçildiyse tarama keşifsel olarak belirtilmelidir.
Yöntem bölümündeki hipotez ve deney protokolü ile birlikte kullanın. Otomatik tablolar sonuç yorumunun yerine geçmez.
