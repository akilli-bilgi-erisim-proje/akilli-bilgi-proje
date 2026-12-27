# TenderAI — Hikmet / güncel kaynak paketi

27 Aralık 2026. Önceki kaynak paketlerinin yerini alır.
Enes, önceki geliştirme verisinin kullanılmamasını bildirdi. Bu nedenle
eski veri, örnek çıktı, sabit veri hash'i ve bu kaynaktan türetilen sorgu
taslağı güncel paketten çıkarıldı. Eski ek/önceki tarihli paketler bu
geliştirmede tekrar kullanılmamalıdır. Enes'in PR #1 örneğinde 0 kimlikli kayıt çıkarılmıştır; 15 benzersiz ilan ve parça doğrulandı.
Yerel düzeltme kopyasıyla iki dosyanın SHA-256 değerleri birebir eşleşir.
Örnek verinin sahibi ve repo aktarımı Enes'tedir (data/sample); bu PR veri dosyası içermez.

Nihai veri kaynağı ve kullanım dayanağı ekip tarafından kesinleşmeden
nihai indeks, 60 sorgu havuzu, etiketleme ve akademik sonuçlar
üretilmemelidir. Örnek veriler yalnızca geliştirme amaçlıdır. Öğretim
elemanının yanıtının yanında kaynağın kullanım şartları/izinleri de
ekipçe doğrulanmalıdır. Bu belge hukuki izin verildiğini ileri sürmez.

Bu kaynak AI destekli geliştirme taslağıdır; Hikmet'in incelemesi,
kendi çalıştırma deneyleri ve sunumdaki açıklamaları ile gerçek katkı
şeffaf şekilde belirtilmelidir.

## API sözleşmesi

```python
from pathlib import Path
from backend.retrieval.engine import SearchEngine

engine = SearchEngine.from_indexes(
    docs_path=Path("/external/approved/docs.jsonl"),
    chunks_path=Path("/external/approved/chunks.jsonl"),
    bm25_index_path=Path("/external/approved/bm25_index"),
    dense_index_path=Path("/external/approved/dense_index"),
    device="cpu",
    rerank_depth=30,
)
result = engine.search(query="bakım hizmeti", mode="hybrid", k=10)
comparison = engine.compare(query="bakım hizmeti", k=10)
```

Dört mod: bm25, dense, hybrid, hybrid_rerank.
search(): {query, mode, results, timings}; compare(): {query, modes}.
Her satır: rank, doc_id, score, title, institution, city, tender_type,
procedure, tender_date, ikn, url, chunk_id, passage, bm25_rank, dense_rank.
compare her iki yöntemin belge sırasını, gösterilen top-k dışında olsa da
aday derinliğinde bulunuyorsa döndürür; yoksa null. search yalnızca istenen
modu çalıştırır. API k 1–20; motorun rerank k değeri rerank_depth'i aşamaz.
İndeksler ve modeller API başlangıcında bir kez yüklenir.

## Veri biçimi / SHA256

Ortak docs.jsonl ve chunks.jsonl. Kimlikler string. Parça → ilan mapping'i
chunk içindeki doc_id alanından gelir; chunk_id parçalanmaz.
Tek parça veya çok parça desteklenir. Enes'in ortak hash algoritması
korunmuştur: her sıradaki [chunk_id, text] için
(json.dumps(..., ensure_ascii=False) + "\n").encode("utf-8") SHA-256'ya
eklenir. Değer her yeni korpus için yeniden hesaplanır; önceki hash
kullanılmaz. FAISS manifest format 2, indeks checksum, ordered corpus hash,
model/versiyon ve boyut. BM25 yükleme:
BM25Retriever.load(path, corpus.chunk_ids, texts=corpus.texts).

## Modüller ve bağımlılıklar

- backend/retrieval/dense.py: E5 query:/passage: önekleri,
  normalize embedding ve FAISS IndexFlatIP, exact cosine.
- fusion.py: RRF, ayarlanabilir k (varsayılan 60).
- rerank.py: query-passage cross-encoder, ayarlanabilir model/depth.
- engine.py: dört yöntem; hibrit aramada BM25+dense paralel.
- backend/eval/metrics.py: P@K, R@K, NDCG@10, RR/MRR.
- query_checks.py: Enes'in gerçek analyze ile hem snowball hem prefix5
  ve hedef ilanın bütün parçalarında no_overlap.
- run_experiments.py: ana karşılaştırma, RRF k, rerank derinliği ve model
  deneyleri, sorgu/grup tabloları, eşli Wilcoxon ve Holm düzeltmesi.
- dataset_gate.py: veri kararının ve dosya hash'lerinin kontrolü.
- preflight.py: model indirmeden çalışma ortamı, veri ve indeks ön kontrolü.
- report_tables.py: tamamlanmış gerçek deneyin tablolarını per-query çıktıdan
  yeniden doğrulayıp Markdown rapor eki oluşturur.
- engine.candidate_rankings(): Enes'in havuzlaması için tek BM25+dense çağrısından
  dört ilan sıralaması; performans zamanı ölçümü değildir.

Önerilen ilk E5 modeli intfloat/multilingual-e5-base; reranker model
varsayılanı ortak config ile uyumlu BAAI/bge-reranker-v2-m3, alternatif deney modeli cross-encoder/mmarco-mMiniLMv2-L12-H384-v1.
Türkçe başarımı gerçek deneyle belirlenecektir. Ortak Python bağımlılıkları:
numpy, scipy, torch, faiss-cpu, sentence-transformers. Model revizyonları ve
ortak sürümler ekipçe sabitlenir.

## İzinli örnek üzerinden geliştirme

Yeni örnek alındığında örnek dosyanın formatı ve hash'i kontrol edilir.
BM25/ön işleme kodu ve model ağırlıkları hazırsa gerçek indeks oluşturulur:

```sh
python -m backend.retrieval.prepare_hikmet build \
  --docs /external/approved/docs.jsonl \
  --chunks /external/approved/chunks.jsonl \
  --dense-index /external/approved/dense_index --device cpu

python -m backend.retrieval.prepare_hikmet verify \
  --docs /external/approved/docs.jsonl \
  --chunks /external/approved/chunks.jsonl \
  --bm25-index /external/approved/bm25_index \
  --dense-index /external/approved/dense_index \
  --query "ÖRNEK_VERİDE_GEÇEN_ONAYLI_SORGU" --k 10 \
  --output /external/approved/smoke.json --device cpu
```

Bu araçlar yalnızca izinli, ekip tarafından seçilmiş girdilerle çalıştırılır.
Çıktı geliştirme kabul kaydıdır, akademik performans deneyi değildir.
Nihai veri değişince iki indeks yeniden üretilir.

## Karşılaştırma ekranı

frontend/src/features/compare/ComparePage.tsx bağımsız React + TypeScript
bileşeni, compareData.ts sözleşme ve doğrulama yardımcıları ve compare.css.
Efe'nin API istemcisi loadComparison prop'u üzerinden bağlanır; ekran kendi
HTTP istemcisini veya ortak sekme/router/API dosyalarını değiştirmez.
Dört yöntem, iki belge sırası, skor, süre, metin ve izinli kaynak bağlantısı;
aynı ilanı diğer sütunlarda vurgulama. Eksik cevap ve HTTP hata durumları
işlenir. Canlı hata durumunda sahte veri gösterilmez. React ve canlı API
entegrasyonu bu ortamda henüz çalıştırılmadı.

## Nihai deney — veri kararı kesinleşene kadar kapalı

docs/dataset_manifest_TEMPLATE.json yalnızca şablondur. Nihai kullanıma
geçmek için ekip kaynak ve kullanım dayanağını doğrulayıp purpose=final,
decision_status=confirmed, dataset_id, source_description, permission_basis
ve docs/chunks **dosya** SHA256 değerlerini doldurur. Bu kontrol, verinin
hukuken izinli olmasını kendi başına ispatlamaz; kararın açık kaydını ve
dosyayla eşleşmesini sağlar. Kesin olmayan veri kararıyla final koşmaz.
Korpus hash'i (sıralı ID+text) dosya SHA256 değerlerinden farklı bir
işleve sahiptir; ikisi de kaydedilir.

queries.jsonl: q01–q60, 20 lexical, 20 semantic (10 synonym/10 no_overlap),
20 constrained. qrels.json: {"q01":{"doc_id":2,...}, ...}; format Enes'le
nihai onaylanacak. 99 ortak çift kör puanlanacaktır.

```sh
python -m backend.eval.run_experiments \
  --docs /external/frozen/docs.jsonl --chunks /external/frozen/chunks.jsonl \
  --queries /external/frozen/queries.jsonl --qrels /external/frozen/qrels.json \
  --dataset-manifest /external/frozen/dataset_manifest.json \
  --bm25-index /external/frozen/bm25_index --dense-index /external/frozen/dense_index \
  --output-dir /external/results/run_001 --device cpu \
  --candidate-depth 200 --k 10 --mrr-cutoff 10 --threshold 1 \
  --rrf-k 60 --rrf-values 10 30 60 100 \
  --rerank-depth 30 --rerank-depths 10 20 30 50 \
  --reranker BAAI/bge-reranker-v2-m3@REV_A \
  --reranker cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@REV_B
```

Gerçek revizyonlar seçilmelidir. Korpus, qrels, sorgu ve indeksler
başlangıç/bitişte hash ile kontrol edilir. Çıktılar per_query.csv,
summary.csv, wilcoxon.csv, run_metadata.json. Geliştirme örneği akademik
başarım verisi değildir; seçim a priori veya ayrı geliştirme setinde,
test seti üzerinde tarama varsa keşifsel raporlanır.

## Test ve açık işler

```sh
python -m unittest discover -s tests -v
node --experimental-strip-types --test frontend/tests/hikmet-compare.test.mjs
```

Bu pakette 47 Python testi (İzmir örneği schema/hash testi dahil) ve 6
TypeScript sözleşme testi başarılı. Diğer testlerde kurgusal dokümanlar ve
kontrollü model yer tutucuları kullanıldı. TENDERAI_APPROVED_SAMPLE_DIR
ile yalnızca güncel izinli İzmir örneğinin yolu verilir. Kurgusal testler
gerçek veri sonuçları değildir. React/TSX derlemesi ve render Efe'nin
Vite iskeletinde doğrulanacaktır.

Enes'in BM25/analyze, gerçek E5/FAISS/CE, Efe'nin API/React iskeleti,
nihai veri kararı, PR inceleme/entegrasyonu, 20 nihai sorgu, 99
bağımsız puanlama, 60 sorgu/etiket ve rapor sonuçları açık.
