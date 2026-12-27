# TenderAI — Hikmet / entegrasyon hazırlığı ve sunum notları

Bu güncelleme bağımsız geliştirmeyi bitirmeye yöneliktir. Efe'nin ana
altyapısı/ortak API istemcisi, Enes'in BM25/analyze/etiketleme kodu ve nihai
veri kararı dış bağımlılıktır. Bu kaynak paketi yalnızca Hikmet'in
modüllerini içerir; AI destekli taslak, Hikmet'in kendi gözden geçirmesi ve
test/sunum katkılarıyla açıklanmalıdır.

## 1. Enes'in havuzlamasına hız kazandıran motor arayüzü

```python
rankings = engine.candidate_rankings(query="...", k=10)
# {"bm25": [doc_id,...], "dense": [...],
#  "hybrid": [...], "hybrid_rerank": [...]}
```

Tek bir BM25 ve tek bir dense çağrısı paralel yapılır. Hybrid RRF ve CE
yeniden sıralama aynı adaylardan hesaplanır. compare() ayrı ayrı dört
yöntemi gerçek süreleriyle ölçmeye devam eder; API sözleşmesi değişmedi.
Havuzlama, birleştirilen aday listesi ve LLM/insan etiketleme Enes'in
görevidir. Bu fonksiyon sadece ilan sıralarını döndürür, etiket üretmez.
k<=rerank_depth; havuzlama derinliği ve yöntemler önceden kararlaştırılır.
Aday setini değiştirirsen etiketleme tutarlılığı tekrar değerlendirilmelidir.
60 sorgu aynı çekirdek arama yolunda, dondurulmuş veri ve indeksle çalıştırılır.

## 2. Ortak altyapı hazır olunca ilk kontrol

Geliştirme için Enes'in PR #1 içindeki izinli data/sample İzmir örneği.
Nihai veri onayı beklenmektedir. PR #1 main'e birleşince aşağıdaki docs/chunks yollarına data/sample kullanılabilir.

```sh
python -m backend.retrieval.preflight \
  --docs /external/izmir/docs.jsonl \
  --chunks /external/izmir/chunks.jsonl \
  --dataset-manifest docs/izmir_development_manifest.json \
  --bm25-index /external/izmir/bm25_index \
  --dense-index /external/izmir/dense_index
```

Ön kontrol gerçek model ağırlığı indirmez veya tahmin yapmaz. Python 3.12,
numpy/scipy/torch/faiss/sentence_transformers importları, veri manifesti,
Enes analyze fonksiyonu, BM25 yükleme imzası, FAISS manifest/checksum/shape
kontrol edilir. BLOCKED durumunda exit code 2; READY_TO_RUN_REAL_SMOKE
durumunda 0. 'Ready' gerçek model sonuçlarının doğrulandığı anlamına
gelmez. Eksik indeksler önce prepare_hikmet build ve Enes'in BM25
kurulum komutu ile oluşturulur. Ardından prepare_hikmet verify gerçek
dört modlu smoke (bilinen ilgili sözcükle) çalıştırılır. React/Vite build
Efe'nin ortak projesinde yapılacaktır.

Bu ortamda yapılan ön kontrol: Python 3.12, NumPy, SciPy ve İzmir veri
hash'i PASS; torch, faiss, sentence-transformers, Enes BM25/analyze modülü,
nihai indeksler eksik. Bu eksiklikler bu yürütme ortamına aittir; ekip
bilgisayarlarının kurulumunu henüz doğrulamıyoruz.

## 3. Gerçek deney sonrasında rapor tabloları

```sh
python -m backend.eval.report_tables \
  --run-dir /external/results/run_001 \
  --output /external/results/run_001/rapor_tablolari.md
```

Yalnızca purpose=final, decision_status=confirmed veri kaydı dahil,
60 sorguluk bütün varyantlara ve dosya hash'lerine sahip tamamlanmış
deney klasörü kabul edilir. Per-query satırlarından ortalamalar ve
Wilcoxon yeniden hesaplanır, summary.csv / wilcoxon.csv ile uyuşması
zorunludur. Ana yöntem başına alt grup tabloları, RRF k, derinlik,
model ve Holm p-değerleri rapor ekine yazılır. Geliştirme verisi, eksik
veya karışmış çıktı kabul edilmez. Tablolar sonuç yorumunun yerine geçmez;
hangi yaklaşımın üstün olduğunu gerçek değerler ve sınırlılıklar
belirler. Bu aşamada hiçbir gerçek performans tablosu üretilmemiştir.

## 4. Hikmet'in PR kapsamı

Ortak main'in ilk commit'i ve Enes'in PR #1 dosya listesi kontrol edildi.
Kişisel branch: hikmet/retrieval-evaluation. Dosya çakışması tespit edilmedi.

- backend/retrieval/: dense.py, fusion.py, rerank.py, engine.py,
  prepare_hikmet.py, preflight.py
- backend/eval/: metrics.py, query_checks.py, dataset_gate.py,
  run_experiments.py, report_tables.py
- frontend/src/features/compare/: ComparePage.tsx, compareData.ts,
  compare.css
- tests/test_hikmet_*.py, frontend/tests/hikmet-compare.test.mjs,
  docs/ içindeki kişisel çalışma/entegrasyon belgeleri.

Enes'in BM25, text_tr, ingest, judge; Efe'nin API, RAG, plot, agreement,
router, ortak API istemcisi, requirements/lockfile ve UI iskeleti
dosyaları değiştirilmez. Ham/işlenmiş ilan verisi, örnek JSON, indeksler,
qrels, model ağırlıkları, .venv, node_modules ve deney çıktıları PR'a
yüklenmez. Ortak veri kullanım kuralları ve dosya yolları korunur.
PR açıklamasında test kapsamı (kontrollü vektörler ve örnek schema),
gerçek test durumu ve AI desteği dürüstçe yazılır.

## 5. Sunumda kendi modüllerini açıklama

- BM25 anahtar kelime eşleşmesi, E5 anlamsal gösterim. Query/passage
  önekleri farklı; normalize vektör iç çarpımı kosinüs benzerliğidir.
  FAISS, tüm parça vektörlerinde exact inner-product arama yapar.
- Bir belgenin birden fazla parçası olabilir. Her yöntemde en iyi
  parçasını alıp belgeye indirgemek, aynı ilanı iki kez saymayı engeller.
  RRF ham BM25/dense skorlarını toplamaz.
- Mini RRF hesabı: BM25 [A,B], Dense [B,C], k=1.
  B=1/(1+2)+1/(1+1)=5/6; A=1/2; C=1/3. Sıra B,A,C.
- Cross-Encoder sorgu ve temsilci belge parçasını birlikte değerlendirir.
  Tüm korpus için daha maliyetli olduğundan sadece hibrit üst adaylara
  uygulanır. Derinlik ve model deneyleri bu kalite/süre dengesine bakar.
- qrels 0/1/2. Precision@K ilk K içindeki ilgili / K; Recall@K ilk K
  ilgili / bilinen ilgili; NDCG dereceli uygunluk ve sırayı dikkate alır;
  MRR ilk ilgili belgenin sırasını dikkate alır.
- Wilcoxon aynı sorgular üzerindeki eşli NDCG farklarına bakar; Holm
  altı ana karşılaştırmada çoklu test düzeltmesidir. p-değeri tek başına
  pratik farkı veya nedenini açıklamaz. 10 sorguluk semantik alt gruplar
  küçük olduğu için betimsel sonuç olarak açıklanır.
- Geliştirme verisi ve kontrollü test sonuçları gerçek model başarımı
  değildir. Nihai korpus, model revizyonları ve çalışma cihazı sabitlenir.

## 6. Doğrulama

47 Python + 6 TypeScript sözleşme testi başarılı. Gerçek BM25/E5/FAISS/
Cross-Encoder inference ve Vite render/build henüz yapılmadı.
Nihai sorgular ve kör 99 puanlama bekliyor; raporun sonuç bölümü
gerçek çıktı gelince tamamlanacaktır.
