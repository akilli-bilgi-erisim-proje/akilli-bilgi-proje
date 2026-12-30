# TenderAI — Nihai deneyden üretilen tablolar
Bu tablolar kayıtlı per-query sonuçlarıyla yeniden karşılaştırıldı; veri ve model kurulumunun doğruluğuna ilişkin bağımsız bir yeni deney değildir.
- Veri sürümü: izmir-final-20261227-r1; 2262 ilan, 2262 parça.
- Korpus SHA-256: `882f592dd486420ff05c3d2ec668868d0cffea89e399ede9b086ed019156c9d4`
- E5: intfloat/multilingual-e5-base (d128750597153bb5987e10b1c3493a34e5a4502a)
- Cihaz: cpu; Python 3.12.16.
- İkili uygunluk eşiği: 1; süreler model yükleme hariç.
Model revizyonları deney kaydında belirtilmiştir.

## Ana karşılaştırma — all (n=60)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 60 | 0.6300 | 0.4132 | 0.7359 | 0.8940 | 0.61 | 0.50 | 0 | 0.00 |
| dense | 60 | 0.5917 | 0.3785 | 0.6784 | 0.8751 | 66.97 | 53.45 | 0 | 0.00 |
| hybrid | 60 | 0.6567 | 0.4329 | 0.7441 | 0.9194 | 79.47 | 67.74 | 0 | 0.00 |
| hybrid_rerank | 60 | 0.6900 | 0.4641 | 0.8149 | 0.9486 | 8972.74 | 8816.92 | 0 | 0.00 |

## Ana karşılaştırma — lexical (n=20)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 20 | 0.6950 | 0.5023 | 0.8614 | 0.9750 | 0.50 | 0.43 | 0 | 0.00 |
| dense | 20 | 0.6400 | 0.4503 | 0.8159 | 1.0000 | 52.44 | 47.31 | 0 | 0.00 |
| hybrid | 20 | 0.7100 | 0.5071 | 0.8667 | 1.0000 | 87.41 | 67.55 | 0 | 0.00 |
| hybrid_rerank | 20 | 0.7450 | 0.5378 | 0.9111 | 1.0000 | 8829.20 | 8570.34 | 0 | 0.00 |

## Ana karşılaştırma — semantic (n=20)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 20 | 0.3850 | 0.3345 | 0.5063 | 0.7071 | 0.54 | 0.33 | 0 | 0.00 |
| dense | 20 | 0.3850 | 0.3112 | 0.4503 | 0.6254 | 57.00 | 46.74 | 0 | 0.00 |
| hybrid | 20 | 0.4300 | 0.3597 | 0.5223 | 0.7583 | 74.59 | 66.06 | 0 | 0.00 |
| hybrid_rerank | 20 | 0.4850 | 0.4294 | 0.6467 | 0.8458 | 9210.43 | 8966.14 | 0 | 0.00 |

## Ana karşılaştırma — synonym (n=10)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 10 | 0.5100 | 0.3595 | 0.6898 | 0.9333 | 0.88 | 0.58 | 0 | 0.00 |
| dense | 10 | 0.6200 | 0.3717 | 0.6304 | 0.8310 | 55.71 | 46.52 | 0 | 0.00 |
| hybrid | 10 | 0.6200 | 0.3954 | 0.6838 | 0.8250 | 77.47 | 66.06 | 0 | 0.00 |
| hybrid_rerank | 10 | 0.7100 | 0.4570 | 0.8005 | 1.0000 | 8819.58 | 8738.43 | 0 | 0.00 |

## Ana karşılaştırma — no_overlap (n=10)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 10 | 0.2600 | 0.3095 | 0.3228 | 0.4810 | 0.19 | 0.17 | 0 | 0.00 |
| dense | 10 | 0.1500 | 0.2507 | 0.2701 | 0.4198 | 58.29 | 52.48 | 0 | 0.00 |
| hybrid | 10 | 0.2400 | 0.3241 | 0.3607 | 0.6917 | 71.70 | 66.05 | 0 | 0.00 |
| hybrid_rerank | 10 | 0.2600 | 0.4019 | 0.4928 | 0.6917 | 9601.28 | 9401.72 | 0 | 0.00 |

## Ana karşılaştırma — constrained (n=20)
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 20 | 0.8100 | 0.4028 | 0.8401 | 1.0000 | 0.80 | 0.58 | 0 | 0.00 |
| dense | 20 | 0.7500 | 0.3739 | 0.7689 | 1.0000 | 91.48 | 72.79 | 0 | 0.00 |
| hybrid | 20 | 0.8300 | 0.4320 | 0.8433 | 1.0000 | 76.40 | 70.29 | 0 | 0.00 |
| hybrid_rerank | 20 | 0.8400 | 0.4250 | 0.8869 | 1.0000 | 8878.60 | 8716.07 | 0 | 0.00 |

## RRF k
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| k=10 | 60 | 0.6400 | 0.4248 | 0.7452 | 0.9130 | 54.32 | 53.41 | 0 | 0.00 |
| k=30 | 60 | 0.6550 | 0.4387 | 0.7462 | 0.9213 | 55.50 | 53.64 | 0 | 0.00 |
| k=60 | 60 | 0.6567 | 0.4329 | 0.7441 | 0.9194 | 79.47 | 67.74 | 0 | 0.00 |
| k=100 | 60 | 0.6583 | 0.4347 | 0.7444 | 0.9211 | 53.96 | 51.62 | 0 | 0.00 |

## Yeniden sıralama derinliği
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| derinlik=10 | 60 | 0.6567 | 0.4329 | 0.7651 | 0.9256 | 2938.64 | 2933.16 | 0 | 0.00 |
| derinlik=20 | 60 | 0.6750 | 0.4550 | 0.8064 | 0.9506 | 6317.22 | 6177.24 | 0 | 0.00 |
| derinlik=30 | 60 | 0.6900 | 0.4641 | 0.8149 | 0.9486 | 8972.74 | 8816.92 | 0 | 0.00 |
| derinlik=50 | 60 | 0.6883 | 0.4716 | 0.8143 | 0.9403 | 14472.22 | 14176.92 | 0 | 0.00 |

## Reranker modeli
| Konfigürasyon | n | P@10 | R@10 | NDCG@10 | MRR@10 | Ort. ms | Medyan ms | İlgili etiketi olmayan sorgu | Etiketsiz@10 ort. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e | 60 | 0.6900 | 0.4641 | 0.8149 | 0.9486 | 8972.74 | 8816.92 | 0 | 0.00 |
| cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@1427fd652930e4ba29e8149678df786c240d8825 | 60 | 0.6217 | 0.4082 | 0.7316 | 0.8951 | 853.57 | 828.42 | 0 | 0.00 |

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
