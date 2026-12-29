# TenderAI — Hikmet Özdemir: yöntem ve deney raporu taslağı

Durum (29 Aralık 2026): yöntem ve nihai veri tanımı hazır; gerçek
arama deneylerinin sonuçları ortak ilgililik etiketlerinden sonra eklenecektir. Bu metin AI destekli taslaktır ve Hikmet'in kendi
incelemesi ve açıklamasıyla nihai rapora çevrilmelidir.

## Anlamsal arama ve indeksleme

Anlamsal erişim modülü, BM25 ile aynı ilan parçalarını kullanır. E5 tabanlı
çok dilli model sorgular ve parçalar için sırasıyla query: ve passage:
önekleriyle gösterim üretir. Vektörler L2 normuna göre normalize edilir.
FAISS IndexFlatIP kullanıldığı için iç çarpım normalize vektörlerde kosinüs
benzerliğine eşittir. Arama, parça ID'si ve benzerlik skoru döndürür. İndeks
manifesti, ID ve metinlerin sırasını ve içeriğini SHA256 ile kontrol ederek
yanlış korpusla yüklenmeyi engeller. Model revizyonu, indeks ve veri
fingerprint'leri deney kaydına girer.

## Hibrit sıralama ve yeniden sıralama

BM25 terim eşleşmesine, dense arama gömme uzayındaki benzerliğe dayanır.
İki yöntem hibrit aramada eşzamanlı çalıştırılır. Parça düzeyindeki
sıralamalarda aynı ilan birden çok kez görülebileceğinden her yöntemde en
iyi parça ile belge düzeyine indirgenir. RRF, yöntemlerin birbirinden farklı
skor ölçeklerini bir aritmetik toplamda karıştırmak yerine sıraları kullanır:

RRF(d) = Σ_m 1 / (k + rank_m(d)).

Bir yöntem d ilanını bulmadığında katkısı sıfırdır. Varsayılan k=60;
deneylerde farklı değerler kullanılabilir. Eşit skorlarda en iyi sıra,
ardından ilan ID'si kararlılığı sağlar. Cross-encoder hibrit sıralamadaki
üst adayların sorgu-parça çiftlerini bir arada değerlendirir. Temsilci
parça daha iyi belge sırası olan yöntemden gelir, eşitlikte BM25 seçilir.
Cross-encoder puanı, RRF puanının üzerine eklenmez.

## Değerlendirme protokolü

- Veri sürümü izmir-final-20261227-r1; 27 Aralık 2026 tarihinde dondurulan
  İzmir Büyükşehir Belediyesi veri seti 2.262 tekil ihale ve 2.262 parça
  içerir. Kaynak ve kapsam sınırlılıkları veri seti bölümünde açıklanır.
- Aynı dondurulmuş veri, aynı 60 sorgu ve aynı qrels tüm karşılaştırmalarda
  kullanılmalıdır. Her sorgunun iki yöntem tarafından ortak görülmesi
  eşleştirilmiş istatistiksel karşılaştırmayı mümkün kılar.
- Üç sorgu grubu: kelime eşleşmesi (20), anlamsal (20, 10 synonym +
  10 no_overlap), kısıtlı (20). Alt gruplarda örneklem küçüktür.
- İlgililik 0/1/2; varsayılan binary eşik 1'dir. Precision@K:
  ilk K içindeki ilgili ilan sayısı / K; Recall@K: ilk K içindeki ilgili
  ilan sayısı / bilinen ilgili ilan sayısı. Qrels eksikliği nedeniyle
  recall korpustaki gerçek bütün ilgili ilanları bilmez.
- İkili metrikler iki eşikle hesaplanır (puan ≥1 ve puan =2). Aynı
  sıralamalardan iki eşik için metrikler yeniden hesaplanır; gecikme ölçümü
  ortaktır. NDCG@10 ve NDCG üzerinden Wilcoxon sonuçları eşiğe göre değişmez.
- NDCG@10, (2^grade-1)/log2(rank+1) toplamının ideal toplamla
  normalizasyonudur. MRR@K, her sorgunun ilk ilgili belge sırasının
  tersinin K kesmesinde ortalamasıdır. MRR kesmesi sonuç tablosunda
  açıkça yazılmalıdır.
- Etiketsiz sonuçlar genel metrik tanımında sıfır kabul edilir; ilgisiz
  oldukları ispatlanmış sayılmaz. Nihai iki eşikli koşuda değerlendirme
  kesmelerinde puansız ihale bulunursa sonuç yazılmaz. Her gruptaki etiketsiz sonuç sayısı ve bilinen
  ilgili ilanı olmayan sorgu sayısı raporlanır.
- Ana karşılaştırmada altı ikili Wilcoxon signed-rank testi, sorgu bazında
  NDCG@10 ile iki yönlü uygulanır. Holm düzeltmesi çoklu testleri kontrol
  etmek için kullanılır. Fark olmayan çiftler ayrıca işaretlenir.
  p-değerleri tek başına pratik önem göstermez; ortalama fark ve örneklem
  büyüklüğüyle birlikte tartışılır.
- Süreler model ve indeks yükleme hariç duvar saati ile ölçülür.
  Hibrit toplam süre, iki paralel aşamanın süreleri toplamı değildir.
  İlk sorgu her varyantta ısınma için çalıştırılır; tekrarlar yapılırsa
  sorgu başına medyan süre alınır. Donanım ve yazılım bilgileri kaydedilir.

## Deneyler

1. Dört yöntem ana karşılaştırması (BM25, Dense, Hybrid, Hybrid+Rerank).
2. RRF k değişimi (başlangıç önerisi: 10, 30, 60, 100).
3. Yeniden sıralama derinliği (10, 20, 30, 50; final ölçüm kesmesinden az
   olmamalı).
4. Cross-encoder modeli karşılaştırması (mMARCO MiniLM ve BGE-reranker-v2-m3
   başlangıç adayları; gerçek Türkçe başarımı ölçülmeden üstünlük iddia edilmez).

Parametre taraması test setine sonradan en iyi seçeneği uyarlayıp bunu bağımsız
test sonucu gibi sunmak için kullanılmamalıdır. Mümkünse ayrı geliştirme
sorgularında seçim yapılıp ana sonuçlar sabit konfigürasyonla raporlanır.
Bu mümkün değilse tarama keşifsel olarak açıkça etiketlenir.

## Sonuçlar — henüz doldurulmadı

Gerçek deney çıktısı summary.csv, per_query.csv, wilcoxon.csv ve
run_metadata.json içinden aktarılmalıdır. Geliştirme örnekleri ile yapılan
kod testleri, akademik başarım değeri değildir. Ana tablo, sorgu alt grubu
tabloları, RRF k / rerank derinliği / model tabloları ve Wilcoxon sonuçları
gerçek bir deney çalıştırılmadan doldurulmayacaktır.

Donanım: [gerçek cihaz, CPU/GPU, RAM ve OS bilgisi]
Veri: izmir-final-20261227-r1; İzmir Büyükşehir Belediyesi açık veri (CC BY 4.0),
2.262 ilan/parça; sıralı korpus SHA-256:
882f592dd486420ff05c3d2ec668868d0cffea89e399ede9b086ed019156c9d4.
Model: [E5 ve reranker revizyonları]
Sorgu/etiket: [60 sorgu ve ortak qrels üretimi, insan değerlendirme yöntemi]
Sınırlılıklar: [pool kapsamı, dil/model, örneklem, ölçüm koşulları]

## Kaynaklar (nihai tez/rapor kaynakça stiline dönüştürülecek)

- Cormack, Clarke ve Büttcher (2009), Reciprocal rank fusion outperforms
  condorcet and individual rank learning methods. SIGIR.
  https://doi.org/10.1145/1571941.1572114
- Wang vd., Multilingual E5 Text Embeddings: A Technical Report, 2024.
  https://arxiv.org/abs/2402.05672
- FAISS: https://github.com/facebookresearch/faiss
- https://huggingface.co/intfloat/multilingual-e5-base
- https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1
- https://huggingface.co/BAAI/bge-reranker-v2-m3

Kaynaklar atıf için nihai raporda okunup doğrulanmalıdır.
