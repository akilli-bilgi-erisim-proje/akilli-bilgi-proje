# TenderAI – Yapay Zekâ Destekli Hibrit İhale ve İş Fırsatı Arama Motoru

**Teknik proje raporu**

| | |
|---|---|
| Ders | TÜBİTAK Akıllı Bilgi Erişim Sistemleri ve Metin Analitiği |
| Proje | 4.1 Hibrit Arama Mimarisi (Sparse BM25 + Dense Embeddings) ve RAG Entegrasyonu |
| Ekip | Hikmet Özdemir (ekip lideri), Enes Gülenç, Efe Dizici |
| Kaynak kod | https://github.com/akilli-bilgi-erisim-proje/akilli-bilgi-proje |
| Tarih | 30 Aralık 2026 |

## Özet

Bu çalışmada, İzmir Büyükşehir Belediyesi'nin 2.262 ihalesinde arama yapan ve ihalelerle ilgili soruları kaynak göstererek cevaplayan bir sistem geliştirildi. Sistem dört arama yöntemi sunar: kelime eşleşmesine dayanan BM25, E5 modeliyle anlamsal arama, ikisini RRF ile birleştiren hibrit arama ve hibrit sonucun cross-encoder ile yeniden sıralanması. 60 sorguda en yüksek ortalama NDCG@10 değerini hibrit + rerank aldı (0,815); onu hibrit arama (0,744), BM25 (0,736) ve anlamsal arama (0,678) izledi. Hibrit arama anlamsal aramadan (fark +0,066; p = 0,011) daha iyi sıraladı. 60 sorguyla hibrit aramanın BM25'ten (fark +0,008; p = 0,534) farklı sıraladığı gösterilemedi. Yeniden sıralama hibrit aramadan (fark +0,071; p = 0,003) daha iyi sıraladı. Soru-cevap bölümünde dil modeli yalnızca bulunan ihalelere dayanır; 20 soruluk deneyde 19 soru tam doğru cevaplandı (%95 güven aralığı %76–%99). Yöntemlerin karşılaştırıldığı ilgililik puanlarını bir dil modeli verdi. 99 çiftte bu puanların üç kişinin ortak puanıyla uyumu orta düzeyde çıktı (kappa 0,47; ağırlıklı kappa 0,65; %95 güven aralığı 0,51–0,77); bu kişilerden biri ChatGPT'nin değerlendirmesini önceden görmüştü.

**Anahtar kelimeler:** ihale arama, hibrit arama, BM25, anlamsal arama, RRF, yeniden sıralama, erişimle desteklenen üretim (RAG), Türkçe bilgi erişimi

## 1. Giriş

### 1.1 Problem

Kamu kurumları birçok ürün, hizmet ve yapım işini ihaleyle satın alır. Bir ihaleyi arayan kişi, ihalenin başlığında hangi kelimenin kullanıldığını çoğu zaman bilmez. Kelime eşleşmesine dayanan arama ise yalnızca sorgudaki kelimeleri içeren belgeleri getirir. Bu çalışmada kullanılan 2.262 ihaleden dört örnek:

**Tablo 1.** Aranabilecek ve ihalelerde kullanılan ifadeler

| Aranabilecek ifade | Geçtiği ihale sayısı | Veride kullanılan ifade | Geçtiği ihale sayısı |
|---|---:|---|---:|
| mazot | 0 | motorin | 5 |
| sivrisinek ilacı | 0 | larvasit | 13 |
| iş elbisesi | 0 | iş kıyafeti | 10 |
| çocuk parkı | 0 | oyun grubu | 11 |

Bu sorun ihalelere özgü değildir. Furnas ve arkadaşları [1], inceledikleri beş alanın hepsinde iki kişinin aynı şey için aynı kelimeyi seçme olasılığının %20'nin altında kaldığını buldu.

Anlamsal arama, metinleri vektörlere çevirerek ortak kelime olmadan da anlamca yakın belgeleri bulabilir. Bu, onun her durumda daha iyi olduğu anlamına gelmez. Modellerin eğitilmedikleri 18 veri setinde denendiği BEIR çalışmasında BM25 sağlam bir karşılaştırma yöntemi olarak öne çıktı, vektörle arama ise çoğu zaman diğer yöntemlerin gerisinde kaldı [2]. Anlamsal aramanın ihalelerde ne kazandırdığı bu yüzden varsayılmamalı, ölçülmelidir.

İkinci zorluk, bulunan ihalelerden cevap çıkarmaktır. "Palmiye kırmızı böceği için hangi tarihlerde ihale yapıldı?" diye soran biri sonuçları tek tek açmak yerine tarihleri görmek ister. Bir dil modeli bu cevabı yazabilir, ancak ihalelere bağlanmazsa yanlış bilgi de üretebilir.

### 1.2 Amaç ve kapsam

Çalışmanın amacı, kelime eşleşmesiyle anlamsal aramayı birleştiren bir ihale arama sistemi kurmak ve bu birleştirmenin ne kazandırdığını ölçmektir. Bunun için:

- İzmir Büyükşehir Belediyesi'nin açık verisinden 2.262 ihalelik sabit bir veri seti hazırlandı.
- Dört arama yöntemi tek bir arama motorunda toplandı.
- Bulunan ihalelere dayanarak cevap veren ve kaynağını gösteren bir soru-cevap bölümü geliştirildi.
- Arama, karşılaştırma ve soru-cevap ekranları olan bir web arayüzü yapıldı.
- Yöntemleri karşılaştırmak için 60 test sorgusu ve değerlendirme kodu hazırlandı.

Çalışma tek bir belediyenin kısa ihale kayıtlarıyla sınırlıdır; şartname metinleri veride yoktur. Hazır modeller kullanıldı, hiçbiri bu veriyle eğitilmedi. Bütün modeller yerelde çalışır.

### 1.3 Araştırma soruları

**Tablo 2.** Araştırma soruları

| No | Soru | Neye bakılır? | Bölüm |
|---|---|---|---|
| S1 | Hibrit arama, tek başına BM25'ten ve anlamsal aramadan daha iyi sıralıyor mu? | 60 sorguda NDCG@10 | 7.1 |
| S2 | Bu fark, eş anlamlı kelimeli ve hiç ortak kelimesi olmayan sorgularda nasıl değişiyor? | Bu iki gruptaki 10'ar sorguda NDCG@10 | 7.1 |
| S3 | Yeniden sıralama sonucu ne kadar iyileştiriyor, ne kadar süre ekliyor? | NDCG@10 ve sorgu süresi | 7.1, 7.2 |
| S4 | Gövdeleme yöntemi aramayı ne kadar etkiliyor? | BM25'te ve hibrit aramada NDCG@10 | 7.3 |
| S5 | Soru-cevap bölümü doğru cevap veriyor mu, gösterdiği kaynak o bilgiyi içeriyor mu? | 20 soruda elle puanlama | 7.4 |
| S6 | Deneylerin dayandığı büyük dil modeli (LLM) puanları insan kararlarıyla uyuşuyor mu? | 99 çiftte ağırlıklı kappa | 6.3 |

İlk üç soru projenin ana sorularıdır. S4 Türkçeye özgü bir tasarım kararını, S5 cevap üretimini, S6 ise ölçümlerin güvenilirliğini inceler.

## 2. Veri seti

### 2.1 Kaynak ve lisans

Çalışmada İzmir Büyükşehir Belediyesi'nin açık veri portalında yayımladığı "Sonuçlanan İhale Bilgileri" veri seti kullanıldı [3]. Veri, CC BY 4.0 ile uyumlu İzmir Büyükşehir Belediyesi Açık Veri Lisansı kapsamında, kaynak gösterilerek kullanılabilir. Projenin başında ulusal ilan portalı ilan.gov.tr de değerlendirildi. Portalın kullanım koşulları içeriğin otomatik kopyalanmasına izin vermediği için bu kaynaktan veri kullanılmadı.

### 2.2 Toplama ve temizleme

Kayıtlar, belediyenin herkese açık servisinden sayfa sayfa indirildi. Servisin bildirdiği toplam kayıt sayısı sayfa sayısını hesaplamaya uygun değildir, çünkü servis kayıtların çoğunu iki kez gönderir. Bu nedenle indirme, art arda dört sayfada hiç ihale gelmeyene kadar sürecek biçimde tasarlandı; arada eksik veya boş bir sayfa görülürse işlem hatayla durur. Projede gerekmeyen IP adresi ve kullanıcı numarası alanları kaydedilmedi.

**Tablo 3.** İndirilen satırlardan tekil ihalelere

| Adım | Kayıt |
|---|---:|
| İndirilen satır (220 sayfa) | 4.605 |
| Her sayfada yinelenen, `IhaleId` değeri 0 olan kayıt | −220 |
| Aynı ihalenin yinelenen kopyaları | −2.123 |
| **Tekil ihale** | **2.262** |

Aynı ihalenin birden fazla kopyası varsa en güncel olanı seçildi. Silinmiş, pasif veya başlıksız ihaleler de elenecekti, ancak veride böyle bir kayıt çıkmadı. Biçimi bozuk 7 ihale kayıt numarası boş bırakıldı.

Kaynak zamanla güncellendiği için veri bu haliyle donduruldu. Dosyaların SHA-256 özetleri depoda saklanır ve deney kodu, veri değişmişse çalışmaz. Böylece bütün yöntemler aynı veri üzerinde karşılaştırılır.

### 2.3 Belgelerin yapısı

Her ihale bir belgedir. Aranan metin; başlık, belediye birimi, il, ihale türü, usul ve ihaleyi açan birimden oluşturuldu:

> 17 ADET OKULDA BAKIM ONARIM YAPILMASI. İzmir Büyükşehir Belediyesi Üst Yapı Yapım İhaleleri Şube Müdürlüğü. İZMİR. 17 ADET OKULDA BAKIM ONARIM YAPILMASI. Tür: YAPIM İHALESİ. Usul: Açık. Birim: Üst Yapı Yapım İhaleleri Şube Müdürlüğü. İhaleyi açan: …

Başlık metinde iki kez geçer: bir kez parçanın üst bilgisinde, bir kez ihale metninde. Bu, başlıktaki kelimelerin BM25'teki ağırlığını bir miktar artırır. İhale tarihi ve kayıt numarası yalnızca sonuç ekranında gösterilir, arama metninde yer almaz.

200 kelimeyi aşan metinler için 50 kelime örtüşen parçalara bölme desteği geliştirildi. En uzun belge 110 kelime olduğundan bu veride her ihale tek parçadır.

### 2.4 Özellikler

**Tablo 4.** Veri setinin özellikleri

| Özellik | Değer |
|---|---|
| Belge / parça | 2.262 / 2.262 |
| Arama metni uzunluğu | ortanca 41, ortalama 43, en fazla 110 kelime |
| Başlık uzunluğu | ortanca 6, ortalama 7, en fazla 41 kelime |
| Belediye birimi | 106 |
| İhale türü | mal alımı 1.419 (%63), hizmet alımı 591 (%26), yapım 252 (%11) |
| Usul | açık 2.078 (%92), pazarlık 173 (%8), istisna 11 (%0,5) |
| İhale yılı | 2019–2026 arası 2.260, 2010 tarihli 2 |

Belgeler kısa ve birbirine benzerdir. 625 ihalenin (%28) başlığı en az bir başka ihaleyle aynıdır; örneğin "Çöp torbası alımı" başlığı 20 ihalede geçer. Bu durum iki sonuç doğurur. Bir sorgunun çok sayıda eşit derecede ilgili belgesi olabilir ve bunların sırası büyük ölçüde rastlantısaldır. Ayrıca bilgi başlıkta yoğunlaştığı için, sorgu başlıktaki kelimeleri kullanmadığında kelime eşleşmesine dayanan yöntemlerin elinde az ipucu kalır.

### 2.5 Sınırlılıklar

- **Kapsam:** Servis, indirme sırasında toplam 2.432 ihale bildirdi ancak 2.262 tanesini (%93) listeledi. Listelenmeyen ihaleler veride yoktur.
- **Tek kurum:** Veri yalnızca İzmir Büyükşehir Belediyesi'ni kapsar. Sonuçlar başka kurumlara veya uzun ihale ilanlarına doğrudan genellenemez.
- **Yinelenen ihaleler:** Kaynak, 6 ihaleyi içeriği aynı iki farklı numarayla kaydetmiştir. Dondurulmuş veri değiştirilmedi.
- **Kısa metin:** Şartname ve ilan metni bulunmaz. Sistem yalnızca yukarıdaki alanlarda geçen bilgilerle arama yapabilir.

## 3. Sistem mimarisi

### 3.1 Genel bakış

TenderAI üç iş yapar: ihale arar, dört arama yöntemini yan yana karşılaştırır ve ihalelerle ilgili soruları kaynak göstererek cevaplar. Sistem iki aşamada çalışır. Hazırlık aşaması bir kez yapılır; açık veri temizlenir ve iki arama indeksi kurulur. Kullanım aşamasında tarayıcıdaki arayüz isteği API'ye gönderir. API arama motorunu, soru-cevapta ayrıca yerelde çalışan dil modelini kullanır.

```mermaid
flowchart LR
    subgraph hazirlik["Hazırlık (bir kez)"]
        veri["İzmir açık verisi"] --> temiz["Temizleme<br/>2.262 ihale"]
        temiz --> bm25["BM25 indeksi"]
        temiz --> faiss["E5 vektörleri<br/>FAISS indeksi"]
    end
    subgraph kullanim["Kullanım (her istekte)"]
        arayuz["React arayüzü"] <--> api["FastAPI"]
        api <--> motor["Arama motoru<br/>BM25 + E5, RRF,<br/>yeniden sıralama"]
        api <--> llm["Ollama<br/>qwen3:8b"]
    end
    bm25 --> motor
    faiss --> motor
```

**Şekil 1.** Sistemin iki aşaması: bir kez yapılan hazırlık ve her istekte çalışan kısım

### 3.2 Bileşenler

**Tablo 5.** Bileşenler ve geliştirenleri

| Bileşen | Klasör | Görevi | Geliştiren |
|---|---|---|---|
| Veri hazırlama | `backend/ingest` | Açık veriyi indirir, temizler, ihale dosyalarını üretir | Enes |
| Kelime araması | `backend/retrieval` | Türkçe ön işleme ve BM25 | Enes |
| Anlamsal arama ve arama motoru | `backend/retrieval` | E5 ve FAISS, RRF, yeniden sıralama; dört yöntemi tek motorda toplar | Hikmet |
| Soru-cevap | `backend/rag` | Bulunan ihalelerden kaynak gösteren cevap üretir | Efe |
| API | `backend/api` | Arayüzden gelen istekleri karşılar | Efe |
| Arayüz | `frontend` | Arama ekranı (Enes), karşılaştırma ekranı (Hikmet), soru-cevap ekranı ve ekranların birleştirilmesi (Efe) | Üç üye |
| Değerlendirme | `backend/eval` | Etiketleme (Enes), metrikler ve deneyler (Hikmet), insan-LLM uyumu, grafikler, RAG deneyi ve büyük harf denemesi (Efe) | Üç üye |

Sunucu tarafı Python ile, arayüz React ve TypeScript ile yazıldı. Başlıca kütüphaneler BM25S, Sentence Transformers, FAISS ve FastAPI'dir. Dil modelini Ollama çalıştırır.

Arama motoru, API'den ve arayüzden bağımsız bir Python kütüphanesidir. API, etiketleme havuzu ve deneyler aynı `SearchEngine` sınıfını kullanır. Böylece deneylerde ölçülen sıralama ile kullanıcının ekranda gördüğü sıralama aynı koddan çıkar.

### 3.3 API

**Tablo 6.** API adresleri

| Adres | Girdi | Cevap |
|---|---|---|
| `/api/search` | Sorgu, yöntem, sonuç sayısı (1–20) | Seçilen yöntemin sıraladığı ihaleler ve geçen süre |
| `/api/compare` | Sorgu, sonuç sayısı (1–20) | Dört yöntemin sonuçları, her ihalenin BM25 ve anlamsal aramadaki sırası |
| `/api/ask` | Soru, kaynak sayısı (1–5) | Önce bulunan ihaleler, sonra cevabın parçaları, en son cevapta geçen kaynak numaraları |

Boş sorgu veya bilinmeyen yöntem gibi geçersiz istekler hata koduyla geri çevrilir.

### 3.4 Tasarım kararları

- **Modeller bir kez yüklenir.** İndeksler ve arama modelleri her istekte değil, sunucu açılırken belleğe alınır.
- **Yanlış indeksle açılmaz.** Her indeks, kurulduğu verinin özetini saklar. Veri değişmiş ama indeks yenilenmemişse sunucu hata vererek durur; aksi halde sistem fark edilmeden yanlış ihaleyi gösterebilirdi.
- **İki arama paralel çalışır.** Hibrit aramada BM25 ve anlamsal arama aynı anda çalıştırılır. Bu veri boyutunda kazancı küçüktür: ana deneyde bir sorgu BM25 ile 0,5 ms, anlamsal aramayla 53 ms, yeniden sıralamayla 8,8 saniye sürdü (ortanca değerler, Tablo 15). Daha büyük bir veride iki arama da uzayacağı için kazancın artması beklenir.
- **Cevap yazıldıkça gösterilir.** Dil modelinin cevabı bitirmesi saniyeler sürer. `/api/ask` bu yüzden cevabı tek parça değil, satır satır JSON olarak gönderir. Kullanıcı önce bulunan ihaleleri görür, cevap bunun üstüne yazılır.
- **Sorular dışarı gönderilmez.** Arama modelleri ve dil modeli bilgisayara bir kez indirilir, sonra yerelde çalışır. API anahtarı veya ücretli bir servis gerekmez.
- **Eski sonuç yenisine karışmaz.** Yeni bir istek başlayınca süren istek iptal edilir. Arama ve karşılaştırma ekranları, eksik ya da başka bir sorguya ait cevabı göstermek yerine hata verir.
- **Model çıktısı düz metindir.** Cevap ekrana HTML olarak değil metin olarak yazılır. Kaynak bağlantıları yalnızca `http` veya `https` ile başlıyorsa tıklanabilir.
- **Kurulum otomatik denenir.** Kod değişen her PR'da GitHub Actions, README'deki kurulumu, testleri ve dört yöntemle bir örnek aramayı temiz bir Windows ve Linux bilgisayarda çalıştırır. Windows'ta çıkan iki sorun düzeltildi: FAISS, yolunda Türkçe harf olan klasördeki indeksi açamıyordu; satır sonları değiştiği için de puan dosyasının özeti tutmuyordu. Ollama kurulmadığından soru-cevap bu testte denenmez.

### 3.5 Sınırlılıklar

- Sistem yerelde ve tek kullanıcı için tasarlandı. Kullanıcı girişi, arama geçmişi ve çok kullanıcılı yük denemesi yoktur.
- Arama modelleri aynı anda tek istek işler, birlikte gelen istekler sıra bekler.
- Yeni ihaleler kendiliğinden eklenmez. Veri değişirse iki indeks elle yeniden kurulur.

## 4. Arama yöntemleri

Sistemde dört yöntem vardır: BM25, anlamsal arama, ikisini birleştiren hibrit arama (RRF) ve hibrit sonucun yeniden sıralanması (hibrit + rerank). Kodda bunların adları sırasıyla `bm25`, `dense`, `hybrid` ve `hybrid_rerank`'tir. Hiçbirinde yer, birim veya usul için ayrı bir filtre yoktur; bu bilgiler ihale metninin parçası olarak aranır.

### 4.1 Türkçe ön işleme ve BM25

#### 4.1.1 Ön işleme

Sorgular ve belgeler aynı adımlardan geçer:

1. **Türkçe küçük harfe çevirme.** Önce "I" harfi "ı"ya, "İ" harfi "i"ye dönüştürülür. Python'un standart küçük harf işlevi "I"yı "i" yaptığı için "ALIMI" kelimesi "alimi" olur ve "alımı" ile eşleşmezdi. Başlıkların çoğu büyük harfle yazıldığından bu adım önemlidir.
2. **Kelimelere ayırma.** Noktalama atılır, sayılar korunur.
3. **Durak kelimeler.** "için", "ve", "ile" gibi tek başına ayırt edici olmayan kelimeler ve tek harfler çıkarılır.
4. **Gövdeleme.** Türkçede bir kelime çok sayıda ek alabildiği için üç seçenek hazırlandı; Bölüm 7.3'te karşılaştırılır.

**Tablo 7.** Üç gövdeleme seçeneği

| Seçenek | Yöntem | "okullarda bakım-onarım hizmeti alımı" | Farklı terim |
|---|---|---|---:|
| `none` | Gövdeleme yok | okullarda, bakım, onarım, hizmeti, alımı | 2.861 |
| `snowball` | Türkçe Snowball gövdeleyicisi [4] | okul, bak, onar, hizmet, al | 2.377 |
| `prefix5` | Kelimenin ilk 5 harfi | okull, bakım, onarı, hizme, alımı | 2.131 |

İlk 5 harfi alma yönteminin seçilme nedeni, Can ve arkadaşlarının [5] Türkçe bilgi erişiminde basit kelime kısaltmanın gelişmiş gövdeleyicilere yakın başarı gösterdiğini bildirmesidir.

İki yöntem de hata yapar. Snowball "okul", "okulda" ve "okulları" kelimelerini aynı gövdede birleştirir, "ilacı" kelimesini de "ilaç" yapar. Buna karşılık "telefon" ve "telefonu" kelimelerini "telefo", "telefonlar" kelimesini "telefon" yaparak birbirinden ayırır. `prefix5` bu üç kelimeyi "telef" altında birleştirir, ancak "okul" ile "okullarda" kelimelerini ("okul" ve "okull") ayırır. Hangi hatanın sonucu daha çok etkilediği Bölüm 7.3'teki deneyle ölçülür.

#### 4.1.2 BM25

BM25, bir belgeyi sorgudaki kelimeleri ne kadar içerdiğine göre puanlar [6]. Az sayıda belgede geçen kelimeler daha değerlidir; bir kelimenin tekrarı giderek azalan katkı sağlar ve uzun belgeler dengelenir. Çalışmada BM25S kütüphanesinin [7] Lucene sürümü kullanıldı:

$$
\text{BM25}(q,d)=\sum_{t\in q}\ln\left(1+\frac{N-n_t+0{,}5}{n_t+0{,}5}\right)\cdot\frac{f_{t,d}}{f_{t,d}+k_1\left(1-b+b\frac{|d|}{L}\right)}
$$

Burada *N* belge sayısı, $n_t$ terimin geçtiği belge sayısı, $f_{t,d}$ terimin belgedeki sıklığı, *|d|* belgenin uzunluğu, *L* ise ortalama belge uzunluğudur. Yaygın kullanılan *k₁* = 1,2 ve *b* = 0,75 değerleri seçildi. Test sorgularına göre ayarlama yapılmadı, çünkü bu sonuçları olduğundan iyi gösterebilirdi.

Bu formül verideki kalıp ifadeleri kendiliğinden etkisizleştirir. "İzmir", "büyükşehir", "tür" ve "usul" kelimeleri bütün belgelerde geçtiği için puana katkıları neredeyse sıfırdır. Sıralamayı "larvasit" veya "tabut" gibi ayırt edici kelimeler belirler.

#### 4.1.3 Sisteme entegrasyon

BM25 modülü ham sorguyu alır, puanı sıfırdan büyük parçaları sıralı döndürür. Hiçbir kelime eşleşmezse sonuç boştur. Çıktı tek başına kullanılabildiği gibi, sıra birleştirme (RRF) ile anlamsal aramayla da birleştirilir.

İndeks parçaları sıra numarasıyla tuttuğundan, veri değişip indeks yenilenmezse sistem hata vermeden yanlış ihaleyi döndürebilirdi. Bunu önlemek için indeksle birlikte verinin özeti saklanır; yüklenen veri farklıysa indeks açılmaz.

#### 4.1.4 Sınırlılıklar

- Yöntem eş anlamlıları bilmez: "mazot" araması "motorin" ihalesini bu kelimeyle bulamaz. Anlamsal arama ve hibrit yöntem bu eksik için eklendi.
- Yazım hataları düzeltilmez.
- Kesme işaretinden sonraki ekler ayrı kelime olur ("Belediye'nin" → "belediye", "nin").

### 4.2 Anlamsal arama

BM25 yalnızca ortak kelimelere bakar. Anlamsal arama ise sorguyu ve ihaleleri aynı uzayda birer vektöre çevirir, vektörü sorgununkine en yakın ihaleleri getirir. Böylece sorguyla hiç ortak kelimesi olmayan bir ihale de bulunabilir.

**Model.** Vektörleri `intfloat/multilingual-e5-base` modeli üretir [8]. Çok dilli olan bu model ihale verisiyle eğitilmedi, hazır haliyle kullanıldı. E5, sorgu ile belgeyi metnin başındaki önekten ayırt eder; bu yüzden sorgulara `query:`, ihale metinlerine `passage:` öneki eklenir. Model en fazla 512 token okur. Bütün metinler modelin kendi tokenizer'ıyla sayıldı: en uzunu 275 token tutuyor, bu yüzden hiçbir metin kesilmedi.

**İndeks ve arama.** Her ihale 768 sayılık bir vektörle gösterilir. Vektörlerin uzunluğu 1'e getirildiği için iç çarpım, kosinüs benzerliğine eşittir:

$$
\cos(q,d)=\frac{\mathbf{q}\cdot\mathbf{d}}{\lVert\mathbf{q}\rVert\lVert\mathbf{d}\rVert}=\mathbf{q}\cdot\mathbf{d}
$$

Vektörler FAISS kütüphanesinin [9] `IndexFlatIP` indeksinde tutulur. Bu indeks yaklaşık arama yapmaz: sorguyu bütün ihalelerle karşılaştırır ve en yakın 200 ihaleyi döndürür. 2.262 ihale için bu yeterince hızlıdır. Ana deneyde bir arama, sorgunun vektöre çevrilmesi dahil ortanca 53 ms sürdü (Tablo 15).

Bu davranış BM25'ten farklıdır. BM25, sorguyla ortak kelimesi olmayan ihaleyi listelemez. Anlamsal arama ise sorgu ne olursa olsun en yakın 200 ihaleyi döndürür; bu yüzden listenin altlarında ilgisiz ihaleler de bulunur.

**Veri denetimi.** İndeksle birlikte modelin adı ve sürümü (`d128750`), ihale metinlerinin sıralı SHA-256 özeti saklanır. Metinler veya sıraları değişmişse indeks açılmaz. Böylece bir vektörün yanlış ihaleyle eşleşmesi önlenir.

**Sınırlılık.** Model ihale metinleriyle eğitilmediği için bu alana özgü terimlerde zorlanabilir. Metinler modele veride yazıldığı gibi verilir ve başlıkların çoğu büyük harflidir; bunun etkisi Bölüm 8.2'de incelenir. Benzerlik puanının mutlak değeri de "ilgili" veya "ilgisiz" demek için kullanılamaz, yalnızca sıralama için anlamlıdır.

### 4.3 Hibrit arama ve yeniden sıralama

**Neden sıralar birleştirilir?** İki yöntemin puanları farklı ölçeklerdedir: BM25 puanının sabit bir üst sınırı yoktur, kosinüs benzerliği ise en çok 1'dir. Bu yüzden puanlar toplanmaz, sıralar birleştirilir. Kullanılan yöntem Reciprocal Rank Fusion'dır (RRF) [10]:

$$
\text{RRF}(d)=\sum_{m}\frac{1}{k+\text{sıra}_m(d)}
$$

Toplam, BM25 ve anlamsal arama üzerinden alınır ve sıra 1'den başlar. Bir yöntem ihaleyi bulamadıysa o yöntemden puan gelmez. *k*, üst sıralar arasındaki farkın etkisini ayarlar: *k* büyüdükçe 1. ile 10. sıranın puanları birbirine yaklaşır ve iki listede birden geçmek daha önemli hale gelir. Ana karşılaştırmada, yöntemi öneren çalışmadaki *k* = 60 değeri kullanılır; diğer değerler Bölüm 7.2'de denenir.

Hibrit arama üç adımda çalışır:

1. BM25 ve anlamsal arama aynı anda çalıştırılır, her biri en çok 200 sonuç döndürür.
2. Sonuçlar ihale düzeyine indirilir: bir ihalenin birden fazla parçası bulunduysa en iyi sıradaki parça alınır. Bu veride her ihale tek parça olduğu için bu adım sıralamayı değiştirmez.
3. İki liste RRF ile birleştirilir. Puanlar eşitse önce iki listedeki en iyi sıraya, sonra ihale numarasına bakılır; böylece aynı iki listeden hep aynı sıralama çıkar. BM25'te eşit skor alan ihaleler için ise böyle bir kural yoktur: sıraları aynı bilgisayarda değişmez, farklı bir işlemcide değişebilir.

**Yeniden sıralama.** E5, sorguyu ve ihaleyi birbirinden ayrı iki vektöre çevirir. Cross-encoder ise sorguyu ve ihale metnini birlikte okur ve bu çift için tek bir ilgililik puanı verir [11]. Bu daha ayrıntılı bir karşılaştırmadır, ancak model her çift için yeniden çalışır. Bu yüzden bütün veriye değil, hibrit aramanın yalnızca ilk 30 ihalesine uygulanır. Kullanılan model, çok dilli BGE-M3 modeli [12] üzerine kurulan `BAAI/bge-reranker-v2-m3`'tür; o da ihale verisiyle eğitilmedi.

Son sıralamayı yalnızca cross-encoder puanı belirler, RRF puanı buna eklenmez. Puanlar eşitse hibrit sıra korunur. Yeniden sıralama listeye yeni ihale ekleyemez: hibrit aramada ilk 30'a giremeyen bir ihale, bu yöntemin sonuçlarında da yer almaz.

## 5. Kaynak gösteren soru-cevap (RAG)

### 5.1 Yaklaşım

Dil modelleri akıcı ama yanlış bilgi üretebilir [13]. İhale tarihi veya kayıt numarası gibi bilgilerde bu kabul edilemez. Bu nedenle erişimle desteklenen üretim (retrieval-augmented generation, RAG) [14] kullanıldı: önce soruyla ilgili ihaleler aranır, sonra dil modelinden yalnızca bu ihalelere dayanan bir cevap istenir. Özgün çalışmada soru kodlayıcısı ile üretici model birlikte eğitilir. Burada hazır modeller eğitilmeden kullanıldı; dil modeli ihalelere yalnızca kendisine verilen metin üzerinden ulaşır.

Cevaptaki her bilginin yanına kaynağının numarası yazdırılır. Kaynak göstermek, cevabın doğrulanabilmesini kolaylaştıran bir yöntemdir [15]. Hazır bir RAG kütüphanesi kullanılmadı, bütün adımlar `backend/rag/generator.py` ve `backend/api/main.py` dosyalarındadır.

### 5.2 Kaynakların seçilmesi

Soru, arama motoruna olduğu gibi verilir ve hibrit arama + yeniden sıralama (`hybrid_rerank`) ile ilk 5 ihale alınır. Dil modeli yalnızca bu 5 ihaleyi gördüğü için üst sıraların doğruluğu burada diğer ekranlardan daha önemlidir. Ana deneyde de en yüksek NDCG@10 değerini bu yöntem aldı (Bölüm 7.1).

Kaynak sayısını modelin bir seferde okuyabildiği metin belirledi. Ollama, modeli bu bilgisayarda varsayılan olarak 4.096 tokenlık bağlamla çalıştırır. Ollama'nın bildirdiği sayıya göre verideki en uzun 5 ihale, yönerge ve soruyla birlikte 2.798 token tutar ve sığar. En uzun 10 ihale 4.994 token tutar ve sığmaz; bu durumda Ollama hata vermeden metnin bir kısmını atar. Kaynaklar fark edilmeden kaybolmasın diye üst sınır 5 olarak belirlendi.

Her ihale modele numarasıyla birlikte verilir: başlık, kurum, ihale tarihi, ihale kayıt numarası ve arama metni. Tarih ve kayıt numarası arama metninde bulunmadığı için ayrıca eklenir.

### 5.3 Modele verilen yönerge

**Tablo 8.** Soru-cevap modeline verilen kurallar

| Kural | Nedeni |
|---|---|
| Yalnızca verilen kaynakları kullan, tahmin yürütme | Uydurma bilgiyi önlemek |
| Her bilginin sonuna kaynağının numarasını yaz | Cevabın kontrol edilebilmesi |
| Soruyla ilgisi olmayan kaynaklardan söz etme | Bulunan 5 ihalenin bir kısmı ilgisiz olabilir |
| Cevap kaynaklarda yoksa yalnızca "Bu bilgi bulunan ihalelerde yer almıyor." yaz | Modelin bilmediğini açıkça söylemesi |
| Kısa ve Türkçe cevap ver | Okunabilirlik ve süre |
| Soruya uyan ihale birden fazlaysa hepsini, tarihi ve kaynağıyla yaz | Aşağıdaki deneme |

Son kural geliştirme sırasında eklendi. "Yangın hortumu ihalesinin kayıt numarası nedir?" sorusuna üç ihale uyduğu halde sistem yalnızca birini yazıyordu. Yeni kural 18 geliştirme sorusunda denendi. Birden fazla ihale uyan 10 soruda hepsini yazan cevap sayısı 1'den 8'e çıktı; tek ihale uyan 5 soruda ve cevabı olmayan 3 soruda sonuç bozulmadı. Bu sorular Bölüm 7.4'teki deneyde kullanılmadı.

### 5.4 Cevabın üretilmesi

Cevabı `qwen3:8b` modeli üretir. Qwen3 açık ağırlıklı bir model ailesidir ve 119 dil ve lehçeyi destekler [16]. 8 milyar parametreli bu sürümü, 16 GB bellekli bir bilgisayarda arama modelleriyle birlikte çalışabilir. Etiketlemede farklı bir model kullanılır, böylece aynı model hem cevap üreten hem puan veren konumda olmaz.

Kelime seçimindeki rastgeleliği azaltmak için sıcaklık 0,1 verildi. Qwen3'ün cevaptan önce uzun bir düşünme metni üretme özelliği kapatıldı, çünkü bekleme süresini uzatır. Ollama kapalıysa veya model indirilmemişse ekranda ne yapılması gerektiği yazar.

### 5.5 Kaynakların gösterilmesi

Cevaptaki `[1]` veya `[2, 3]` biçimindeki numaralar kodla ayıklanır. Listede olmayan bir numara, örneğin 5 kaynak varken `[7]`, kaynak sayılmaz. Ekranda her numara bir düğmedir; tıklanınca o ihalenin kartı açılır, karttan belediyenin kaynak sayfasına gidilir. Kullanıcı bulunan 5 ihalenin hepsini görür, cevapta kullanılanlar ayrıca işaretlenir.

![Soru-cevap ekranı: cevap, içindeki kaynak numaraları ve bulunan ihaleler](gorseller/soru-cevap-ekrani.png)

**Şekil 2.** Soru-cevap ekranı: cevap, içindeki kaynak numaraları ve bulunan ihaleler

### 5.6 Sınırlılıklar

- **Yalnızca ilk 5 ihale:** Soruya 5'ten fazla ihale uyuyorsa hepsi yazılamaz. "Kaç ihale yapıldı?" gibi sayma sorularının cevabına bu yüzden güvenilmemelidir.
- **Aramaya bağımlılık:** Doğru ihale ilk 5'e giremezse model doğru cevap veremez.
- **Kaynak denetimi:** Kod, numaranın listede olduğunu denetler; bilginin o ihalede gerçekten yazdığını denetlemez. Ekranda bu yüzden cevabın kaynağından kontrol edilmesi istenir.
- **Veride olmayan bilgiler:** Kazanan firma ve sözleşme bedeli gibi bilgiler veri setinde yoktur.
- **Tek soru:** Her soru bağımsızdır, sistem önceki soruları hatırlamaz.

## 6. Değerlendirme yöntemi

### 6.1 Test seti

Arama yöntemlerini karşılaştırmak için sorgulardan ve bu sorgulara verilen ilgililik puanlarından oluşan bir test seti hazırlandı.

#### 6.1.1 Sorgular

Test seti 60 sorgudan oluşur. Üç grup üyesinin her biri 20 sorgu hazırladı.

**Tablo 9.** 60 sorgunun türleri

| Tür | Ölçtüğü beceri | Örnek | Adet |
|---|---|---|---:|
| Kelime eşleşmeli | Belgede geçen kelimeyi bulma | "yangın hortumu" | 20 |
| Anlamsal, eş anlamlı | En az bir anahtar kelimenin eş anlamlısını tanıma | "mazot ve benzin alımı" → motorin ihalesi | 10 |
| Anlamsal, ortak kelimesiz | Hiç ortak kelime olmadan anlamı yakalama | "seyyar kitaplık otobüsü" → gezici kütüphane ihalesi | 10 |
| Koşullu | Konuyla birlikte yer, birim veya usul koşulunu karşılama | "Buca ilçesinde park yenileme işi" | 20 |

Anlamsal sorgular belirli bir hedef ihale düşünülerek yazıldı. Ortak kelimesiz sorgularda koşul gözle değil kodla denetlendi: durak kelimeler çıkarılıp gövdeleme yapıldıktan sonra sorgu ile hedef ihale arasında, `snowball` ve `prefix5` seçeneklerinin ikisinde de ortak terim kalmamalıdır. Hedef ihale otomatik olarak ilgili sayılmaz; havuza girerse diğerleri gibi puanlanır.

Sorgular yazılırken arama sonuçlarına bakılmaması kararlaştırıldı. Aksi halde bir yöntemin zaten bulduğu ihalelere uygun sorgular seçilebilir ve karşılaştırma o yöntemi kayırırdı. q01–q20 sorgularını bir yapay zekâ aracı veriyi inceleyerek önerdi, Enes seçip onayladı. q21–q40 sorgularını Hikmet yapay zekâ desteğiyle hazırladı. q41–q60 için adayları bir yapay zekâ aracı, veriden rastgele çekilen ihalelere bakarak önerdi; Efe 20'sini onayladı.

#### 6.1.2 Havuzlama

60 sorgunun 2.262 ihaleyle bütün eşleşmelerini, yani yaklaşık 136 bin çifti puanlamak mümkün değildir. Bu nedenle bilgi erişiminde yaygın olan havuzlama yöntemi kullanılır [17]: yalnızca arama yöntemlerinin üst sıralarda getirdiği ihaleler puanlanır.

Havuz 18 arama ayarının sonuçlarından kurulur. Dört ana yöntemden ve iki ek gövdeleme seçeneğinin BM25 aramalarından ilk 20, deneylerde denenecek diğer ayarlardan (RRF sabiti, yeniden sıralama derinliği ve modeli, gövdelemeli hibrit arama) ilk 10 ihale alınır. Yalnızca ana yöntemler havuzlansaydı, sonradan denenen bir ayarın bulduğu yeni ihaleler puansız kalır ve haksız yere ilgisiz sayılırdı.

Havuzdaki ihaleler numaralarına göre sıralanır; hangi yöntemin hangi sırada bulduğu puanlayana gösterilmez. Havuz kurulduktan sonra sorgular veya veri değişirse kod eski havuzu kabul etmez. Havuz dosyası arama ayarlarını, model sürümlerini ve indeks özetlerini de saklar. Deneylerden sonra ayrı bir denetim, sonuçların aynı girdilerle üretildiğini ve ölçülen ilk sonuçlarda puansız ihale kalmadığını kontrol eder. Bu denetim ana deneyin iki eşiğinde ve gövdeleme deneyinde sorunsuz geçti.

İlk havuzda 2.443 çift oluştu. Ana deney başka bir bilgisayarda çalıştırılınca, eşit puanlı ihalelerin sırası değiştiği için ilk 10'a puansız iki çift girdi. Bunlar aynı model ve yönergeyle puanlanıp havuza eklendi, ikisi de 0 aldı; önceki puanlar değiştirilmedi. Son havuzda 2.445 çift vardır; bir sorguya en az 26, en çok 68, ortalama 41 ihale düştü.

| Modelin puanı | Çift | Pay |
|---:|---:|---:|
| 2 | 366 | %15 |
| 1 | 661 | %27 |
| 0 | 1.418 | %58 |

Ortak kelimesiz 10 sorgunun 9'unda, sorgu yazılırken düşünülen hedef ihale havuza hiç girmedi: 18 ayarın hiçbiri onu havuza alınan üst sıralarda getirmedi. Eş anlamlı 10 sorgunun hedeflerinin hepsi havuzdadır. Bunun indeks hatası olmadığı ayrıca denetlendi: tek başına anlamsal arama bu 9 hedefi 46. ile 1.176. sıralar arasına koyuyor. Aynı konudaki başka ihaleler bulunmuş olabilir (örneğin "oftalmoloji cihazı" aramasında başka bir göz muayene üniti ihalesi), ama 9 hedefin kendisi puansız kaldığı için ölçülere yansımaz. Bu yüzden ortak kelimesiz sorgulardaki NDCG ve duyarlılık değerleri olduğundan yüksek çıkabilir ve asıl hedefin bulunduğu biçiminde yorumlanmamalıdır. Yukarıdaki iki çift dışında havuz, sonuçlar görüldükten sonra değiştirilmedi. Ayrıca 3 sorguda (q12, q13, q30) havuzdaki hiçbir ihale 2 almadı; dar eşikte bu sorguların kesinlik, duyarlılık ve MRR değeri 0 sayılır.

#### 6.1.3 İlgililik puanları

**Tablo 10.** İlgililik puanlarının anlamı

| Puan | Anlamı |
|---:|---|
| 2 | Çok ilgili: aranan iş, ürün veya hizmet bu ve varsa koşula da uyuyor |
| 1 | Kısmen ilgili: konuyla bağlantılı, ama başka bir iş veya bir koşula uymuyor |
| 0 | İlgisiz: konusu farklı veya yalnızca "alım", "bakım" gibi genel bir kelime ortak |

Havuzdaki bütün çiftleri yerelde çalışan `gemma3:12b` dil modeli puanlar. Bu işlem Apple M4 işlemcili bir bilgisayarda yaklaşık 6 saat sürdü. Dil modellerinin ilgililik puanlamasında insanlara yakın sonuç verebildiği bildirilmiştir [18], ancak bu her veri ve model için geçerli sayılamaz; bu yüzden puanlar ayrıca insan değerlendirmesiyle denetlenir. Soru-cevap bölümünde kullanılan `qwen3:8b` modeli puanlamada kullanılmaz, böylece aynı model hem cevap üreten hem değerlendiren konumda olmaz.

Modele yönerge, sorgu ve ihalenin başlığı, birimi, türü, usulü ve tarihi verilir. Model kısa bir gerekçe ve puan döndürür. Yönerge, test setine alınmayan birkaç deneme sorgusuyla düzenlendi. İlk halinde model, "okulların tamiratı" aramasında yalnızca "tamir" kelimesi ortak olan araç bakım ihalelerine de 1 veriyordu. Yönergeye örnekler eklenince bu eğilim azaldı ama tamamen kaybolmadı. Bu nedenle kesinlik, duyarlılık ve MRR iki ayrı eşikle verilir: 1 ve 2 puanı ilgili sayan geniş eşik ile yalnızca 2 puanı ilgili sayan dar eşik. İkisi arasındaki fark, 1 puanındaki olası cömertliğin sonuçları ne kadar etkilediğini gösterir. NDCG puanların derecesini doğrudan kullandığı için eşikten etkilenmez.

#### 6.1.4 İnsan değerlendirmesiyle denetim

Üç grup üyesi aynı 99 çifti puanladı. Çiftler, modelin 0, 1 ve 2 verdiği çiftlerden 33'er tane olacak biçimde rastgele seçildi. Puanlama dosyasında modelin puanı yer almadı ve her üye çiftleri farklı sırada gördü.

Enes ve Efe modelin puanlarını görmeden puanladı. Hikmet ise daha önce bu çiftler için yapılmış bir yapay zekâ değerlendirmesini görmüştü. Bu değerlendirme `gemma3:12b`'nin değil, ChatGPT'nindi. Hikmet 99 çifti sonra terminalde baştan puanladı; üç çiftte (sorgu/ihale numarası q02/6234, q22/6400 ve q35/299) ölçütleri netleştirmek için ChatGPT'ye danıştı, nihai puanları kendisi girdi. Bu yüzden onun puanları kör sayılmaz. Bunun sonuçlara etkisi Bölüm 6.3'te ayrıca hesaplandı.

Uyumun nasıl hesaplandığı, sonuçları ve yorumu Bölüm 6.3'tedir.

### 6.2 Ölçüler ve istatistik testi

Dört yöntem aynı veri, aynı 60 sorgu ve aynı ilgililik puanlarıyla karşılaştırılır. Her sorguda ilk 10 ihaleye bakılır ve 60 sorgunun ortalaması verilir.

**Tablo 11.** Kullanılan ölçüler

| Ölçü | Ne söyler? | Bir sorgu için hesabı |
|---|---|---|
| NDCG@10 | Çok ilgili ihaleler üst sıralarda mı? | Aşağıdaki formül |
| Kesinlik (Precision@10) | İlk 10 sonucun ne kadarı ilgili? | İlk 10'daki ilgili ihale sayısı / 10 |
| Duyarlılık (Recall@10) | Bilinen ilgili ihalelerin ne kadarı ilk 10'da? | İlk 10'daki ilgili ihale sayısı / bilinen ilgili ihale sayısı |
| MRR@10 | İlk ilgili ihale kaçıncı sırada? | 1 / sıra; ilk 10'da ilgili ihale yoksa 0 |
| Süre | Kullanıcı ne kadar bekler? | Sorgudan sonuca kadar geçen gerçek süre |

Ana ölçü NDCG@10'dur [19], çünkü hem sırayı hem de 0, 1, 2 puanlarının derecesini hesaba katar:

$$
\text{NDCG@10}=\frac{\text{DCG@10}}{\text{ideal DCG@10}},\qquad \text{DCG@10}=\sum_{i=1}^{10}\frac{2^{g_i}-1}{\log_2(i+1)}
$$

Burada *gᵢ*, *i*. sıradaki ihalenin puanıdır. İdeal DCG, puanlanmış ihaleler en yüksek puandan başlayarak sıralansaydı elde edilecek değerdir. Sonuç 0 ile 1 arasındadır.

**İki eşik.** Kesinlik, duyarlılık ve MRR için her ihalenin ya ilgili ya ilgisiz sayılması gerekir. Bu yüzden üçü de iki kez hesaplanır: 1 ve 2 puanı ilgili sayan geniş eşikle ve yalnızca 2 puanı ilgili sayan dar eşikle. Aramalar bir kez yapılır, iki eşik aynı sıralamalara uygulanır. NDCG@10 ve süre eşikten etkilenmez.

**Puansız ihaleler.** Ölçülen ilk 10 sonucun içinde puanlanmamış bir ihale varsa deney kodu sonuç yazmadan durur. Böylece puansız bir ihale fark edilmeden ilgisiz sayılmaz. Bilinen ilgili ihalesi olmayan sorguların sayısı da verilir.

**İstatistik testi.** Yöntemler aynı sorgularda ölçüldüğü için sorgu sorgu eşleştirilerek karşılaştırılır. Dört yöntemden oluşan altı ikilinin NDCG@10 değerlerine iki yönlü Wilcoxon işaretli sıra testi [20] uygulanır; bu test farkların normal dağıldığını varsaymaz. Altı test birlikte yapıldığı için p değerleri Holm yöntemiyle [21] düzeltilir. p değeri farkın büyüklüğünü göstermez, bu yüzden ortalama fark da verilir.

**Süre ölçümü.** Süreye modellerin ve indekslerin yüklenmesi katılmaz. Her ayarda ölçümden önce bir ısınma sorgusu çalıştırılır. Hibrit aramada iki yöntem aynı anda çalıştığı için toplam süre, ikisinin sürelerinin toplamı değildir.

### 6.3 İnsan-LLM uyumu

Arama deneylerindeki bütün ölçümler, `gemma3:12b` modelinin verdiği ilgililik puanlarına dayanır. Bu puanlar insan kararlarından uzaksa yöntemlerin karşılaştırması da yanıltıcı olabilir. Bu bölüm, üç grup üyesinin elle puanladığı 99 çiftle modelin puanlarını denetler. Puanların anlamı, çiftlerin seçilmesi ve kör puanlamanın kuralları Bölüm 6.1'de anlatıldı.

İnsanların her çifte aynı puanı vermesi de beklenmez. Voorhees [22], farklı kişilerin ilgililik kararları belirgin biçimde ayrılsa bile arama yöntemlerinin sıralamasının büyük ölçüde aynı kaldığını gösterdi. Ancak bu bulgu insan kararları içindir. Bir dil modeli hep aynı yönde hata yapıyorsa belirli bir yöntemi kayırabilir. Bu yüzden burada yalnızca uyumun büyüklüğüne değil, hataların yönüne de bakılır.

#### 6.3.1 Hesaplama

**Ortak insan puanı.** Puanları veren dil modeli (LLM), üç üyenin puanlarının ortancasıyla karşılaştırılır. En az iki üye aynı puanı verdiyse ortanca o puandır, üçü de farklı puan verdiyse 1'dir.

**Kör olmayan puanlar.** Hikmet, ChatGPT'nin değerlendirmesini önceden gördü (Bölüm 6.1.4). İki dil modeli benzer kararlar verebileceği için onun puanları LLM'inkilere olduğundan yakın çıkabilir. Bu nedenle Tablo 12'deki sorular iki kez cevaplanır: önce planlandığı gibi üç üyeyle, sonra yalnızca Enes ve Efe'nin puanlarıyla. İki kişinin ortancası alınamadığı için ikinci hesapta bu iki üyenin oranlarının ortalaması kullanılır. Cevaplar ayrılırsa ikinci hesap esas alınır. Bu kural, uyum hesaplanmadan önce kondu.

**Ölçüler.** Aynı puan oranı, Cohen'in kappa katsayısı [23] ve karesel ağırlıklı kappa [24] hesaplanır. Ana ölçü ağırlıklı kappa'dır, çünkü puanlar sıralıdır: ilgisiz bir ihaleye 2 vermek, 1 vermekten daha büyük bir hatadır. Bu ölçü 0 ile 2 arasındaki ayrılığı, 0 ile 1 arasındakinden dört kat ağır sayar. Üyelerin kendi aralarındaki uyumu da verilir, çünkü insanların anlaşamadığı yerde LLM'den tam uyum beklenemez.

$$
\kappa_w = 1 - \frac{\sum_{i,j} (i-j)^2 O_{ij}}{\sum_{i,j} (i-j)^2 E_{ij}}
$$

Burada *O*, bir tarafın *i*, diğerinin *j* puanını verdiği çift sayısıdır. *E*, iki tarafın puanları birbirinden bağımsız olsaydı beklenen sayıdır. Sonuç 1 ise uyum tamdır, 0 ise şans düzeyindedir.

**Güven aralığı.** 99 çift, yerine koyarak 2.000 kez yeniden seçilir ve ağırlıklı kappa her seferinde baştan hesaplanır. Sonuçların ortadaki %95'i güven aralığını verir (bootstrap [25]).

Hesabı `backend/eval/agreement.py` yapar ve sonucu `docs/results/agreement.json` dosyasına yazar. Boş veya geçersiz bir puan varsa ya da üyelerin puanladığı çiftler aynı değilse kod sonuç üretmeden durur.

#### 6.3.2 Sonuçların nasıl yorumlanacağı

Yorum sonuca göre seçilmesin diye aşağıdaki sorular ve ölçütler, puanlar belli olmadan yazıldı ve depoya kaydedildi (commit `46b08fe`).

**Tablo 12.** Uyum sonuçlarının yorumlanma kuralları

| Soru | Bakılan değer | Yorum |
|---|---|---|
| LLM bir üye kadar tutarlı mı? | LLM'in üç üyeyle ağırlıklı kappa ortalaması | Üyelerin kendi aralarındaki en düşük değerden küçük değilse evet |
| 2 puanı güvenilir mi? | LLM'in 2 verdiği çiftlerde ortak insan puanının da 2 olma oranı | Yarının altındaysa deney sonuçları kesin değil, yalnızca eğilim olarak yorumlanır |
| 1 puanı fazla cömert mi? | LLM'in 1 verdiği çiftlerde ortak insan puanının 0 olma oranı | Yarıyı aşarsa yalnızca 2'yi ilgili sayan dar eşik esas alınır |
| 0 puanı ilgili ihaleleri kaçırıyor mu? | LLM'in 0 verdiği çiftlerde ortak insan puanının 1 veya 2 olma oranı | Oran havuzdaki 0 sayısıyla çarpılır, kaçırılan ilgili ihalelerin tahmini sayısı verilir |

Sınır olarak yarının seçilmesinin nedeni şudur: bu sınır geçilirse puan, doğru olduğundan daha çok yanılıyor demektir. Son üç oranın her biri yaklaşık 33 çifte dayandığı için Wilson güven aralığıyla [26] birlikte verilir.

İlk soruda LLM ortak insan puanıyla değil, üyelerle tek tek karşılaştırılır. Ortanca kişisel farkları azalttığı için LLM'in onunla uyumu genellikle daha yüksek çıkar. Bu değeri iki üye arasındaki uyumla karşılaştırmak LLM'i kayırırdı.

Çiftler LLM'in puanlarına göre dengeli seçildiği için örnekteki aynı puan oranı bütün havuzu göstermez. Havuz için bu oran her LLM puanında ayrı hesaplanır, sonra o puanın havuzdaki payıyla ağırlıklandırılarak toplanır.

Sözel karşılık için Landis ve Koch'un ölçeği [27] ağırlıksız kappa'ya uygulanır: 0,00–0,20 çok zayıf, 0,21–0,40 zayıf, 0,41–0,60 orta, 0,61–0,80 güçlü, 0,81–1,00 neredeyse tam uyumdur. Bu sınırlar yazarların kendi seçimidir, kesin kural değildir.

#### 6.3.3 Sonuçlar

**Tablo 13.** LLM ile üyelerin ve üyelerin kendi aralarındaki uyumu (99 çift)

| Karşılaştırma | Aynı puan | Kappa | Ağırlıklı kappa | %95 güven aralığı |
|---|---:|---:|---:|---:|
| LLM – ortak insan puanı | %65 | 0,47 | 0,65 | 0,51–0,77 |
| LLM – Efe | %59 | 0,38 | 0,65 | 0,51–0,75 |
| LLM – Enes | %46 | 0,20 | 0,36 | 0,22–0,49 |
| LLM – Hikmet | %69 | 0,53 | 0,69 | 0,55–0,79 |
| Efe – Enes | %62 | 0,38 | 0,56 | 0,42–0,69 |
| Efe – Hikmet | %74 | 0,60 | 0,80 | 0,70–0,88 |
| Enes – Hikmet | %59 | 0,32 | 0,50 | 0,34–0,64 |

Sonraki tabloda her sütun, LLM'in o puanı verdiği çiftleri gösterir.

**Tablo 14.** LLM puanlarına karşı ortak insan puanları (çift sayısı)

| Ortak insan puanı ↓ / LLM puanı → | 0 | 1 | 2 |
|---|---:|---:|---:|
| 0 | 22 | 8 | 1 |
| 1 | 7 | 12 | 2 |
| 2 | 4 | 13 | 30 |

1. **LLM bir üye kadar tutarlı mı?** Üç üyeyle evet: LLM'in üyelerle ağırlıklı kappa ortalaması 0,56, üyelerin kendi aralarındaki en düşük değer 0,50.
2. **2 puanı güvenilir mi?** LLM'in 2 verdiği çiftlerde ortak insan puanının da 2 olma oranı: 30/33 çift, %91; %95 güven aralığı %76–%97. Oran yarının altında olmadığı için sonuçlar 8.1'deki kurallarla yorumlanır.
3. **1 puanı fazla cömert mi?** LLM'in 1 verdiği çiftlerde ortak insan puanının 0 olma oranı: 8/33 çift, %24; %95 güven aralığı %13–%41. Oran yarıyı aşmadığı için geniş eşik de kullanılabilir.
4. **0 puanı ilgili ihaleleri kaçırıyor mu?** LLM'in 0 verdiği çiftlerde ortak insan puanının 1 veya 2 olma oranı: 11/33 çift, %33; %95 güven aralığı %20–%50. Havuzdaki 1.418 sıfır puana uygulanırsa kaçırılan ilgili ihale sayısı yaklaşık 473 olur (aralık 280–715). Örnekteki 11 çiftin 7'sinde insan puanı 1'dir, yani bunların çoğu aranan işin kendisi değil, onunla bağlantılı işlerdir.

LLM ile ortak insan puanı arasındaki kappa, Landis ve Koch ölçeğinde orta uyuma karşılık gelir. LLM'in her puanı havuzdaki payıyla ağırlıklandırıldığında, bütün havuzda ortak insan puanıyla aynı olma oranı yaklaşık %62 olarak tahmin edilir.

**Yalnızca kör puanlayan iki üyeyle.** 2. ve 3. sorunun cevabı değişmez: oranlar sırasıyla %88 ve %32 olur. 4. sorudaki oran %47'ye, kaçırılan ilgili ihale tahmini de yaklaşık 666'ya çıkar. 1. sorunun cevabı ise değişir: LLM'in bu iki üyeyle ortalaması 0,50, iki üyenin kendi arasındaki değer 0,56 oldu. Bölüm 6.3.1'deki kurala göre bu hesap esas alınır, yani LLM'in bir üye kadar tutarlı olduğu söylenemez.

#### 6.3.4 Ayrılan puanlar

99 çiftin 35'inde LLM ile ortak insan puanı ayrıldı. LLM bunların 24'ünde insanlardan düşük, 11'inde yüksek puan verdi. Yani LLM insanlardan daha katıdır. Fark üç üyede de aynı yöndedir ama büyüklüğü değişir: LLM'in düşük ve yüksek kaldığı çift sayısı Efe'ye göre 22 ve 19, Enes'e göre 43 ve 10, Hikmet'e göre 22 ve 9'dur.

**LLM'in düşük puan verdiği çiftler.** En kalabalık grup, LLM'in 1, insanların 2 verdiği 13 çifttir. Bunların 9'u koşullu sorgulardadır. Örneğin "itfaiye için yemek hizmeti" (q58) aramasında Maaş Tahakkuk Şube Müdürlüğü'nün öğle yemeği hizmetine üç üye de 2, LLM ise 1 verdi. Tablo 10'a göre koşula uymayan ihale 1 almalıdır; burada LLM yönergeye insanlardan daha sıkı uydu. "firewall lisans yenileme" (q50) aramasında da üç üye "Yazıcı Yönetim Yazılımı İçin Lisans" ihalesine 2, LLM 0 verdi. Bu örnekler insan puanlarının da kesin doğru sayılamayacağını gösterir.

**LLM'in yüksek puan verdiği çiftler.** LLM'in 1 verdiği, ortak insan puanının 0 olduğu 8 çift vardır. Bunlarda çoğunlukla yalnızca genel bir kelime veya birim ortaktır:

- "araçlar için zorunlu trafik sigortası" (q43) → "Ford ve Temsa Marka Araçlar İçin Yedek Parça Alımı": yalnızca "araçlar" kelimesi ortaktır.
- "hidrolik mantar bariyerlerin bakımı" (q24) → "Tuvalet Temizliği, Mobil Tuvalet Kiralanması ve Bakım Onarım Hizmeti": LLM gerekçesine "Bakım kelimesi ortak, ancak konu farklı" yazdığı halde 1 verdi.
- "itfaiyeciler için alev almaz elbise" (q10) → "Spor Malzemeleri Alımı": alımı yapan birim itfaiyedir, aranan ürün farklıdır.

Aynı eğilim yönerge hazırlanırken de görülmüştü (Bölüm 6.1.3).

**Yöntemlere etkisi.** LLM'in düşük puan verdiği 24 çiftin 8'i BM25'in ilk 10 sonucundadır. Bu sayı anlamsal aramada 3, hibrit aramada 1, hibrit + rerank'te 2'dir. LLM'in yüksek puan verdiği 11 çiftin ise yalnızca 1'i BM25'in ilk 10 sonucundadır. Örnek küçük olduğu için buradan kesin bir sonuç çıkmaz, ama LLM puanları BM25'i olduğundan biraz kötü göstermiş olabilir.

#### 6.3.5 Sınırlılıklar

- **Az sayıda çift:** 99 çift havuzun küçük bir bölümüdür. LLM'in her puanı için yaklaşık 33 çift vardır, bu yüzden Bölüm 6.3.2'deki oranların güven aralığı geniştir.
- **Bağımsızlık varsayımı:** Güven aralığı çiftleri birbirinden bağımsız sayar. Bazı çiftler aynı sorgudan geldiği için gerçek belirsizlik biraz daha büyük olabilir.
- **Dengeli seçimin bilinmesi:** Üyeler, çiftlerin LLM'in üç puanından eşit sayıda seçildiğini bilerek puanlar. Bu bilgi kararlarını farkında olmadan etkileyebilir.
- **Kör olmayan puanlar:** Hikmet'in puanları kör olmadığı için üç üyeyle bulunan uyum olduğundan yüksek çıkabilir. Kör puanlayan iki üyeyle yapılan hesap bu yüzden ayrıca verildi.
- **Değerlendirenler:** Puanlayan üç kişi sistemi geliştiren kişilerdir ve ihale uzmanı değildir. Koşullu sorgularda yönergeden ayrıldıkları da oldu (Bölüm 6.3.4).
- **Puanlar düzeltilmez:** İnsan puanları LLM'inkilerin yerine yazılmaz, bütün deneyler LLM puanlarıyla yapılır. Uyum düşük çıkarsa puanlar değil, sonuçların yorumu değişir.

## 7. Deneyler ve bulgular

Arama deneylerinin hepsi aynı veri sürümü (`izmir-final-20261227-r1`), aynı 60 sorgu ve aynı ilgililik puanlarıyla yapılır. Süreler AMD EPYC 9V74 işlemci (9 sanal çekirdek) ve 10 GB bellek bulunan bir bulut bilgisayarında (Linux, Python 3.12.16) ölçüldü; arama modelleri işlemcide çalıştı. Kullanılan model sürümleri: E5 `d128750`, `bge-reranker-v2-m3` `953dc6f` ve `mmarco-mMiniLMv2-L12-H384-v1` `1427fd6`.

### 7.1 Dört yöntemin karşılaştırılması

Bu deney S1, S2 ve S3 sorularını inceler. Ayarlar deneyden önce belirlendi: RRF sabiti 60, yeniden sıralama derinliği 30, model `bge-reranker-v2-m3`.

**Tablo 15.** Dört yöntemin 60 sorgudaki ortalaması. Geniş eşikte 1 ve 2, dar eşikte yalnızca 2 puanı ilgili sayılır

| Yöntem | NDCG@10 | Kesinlik (geniş) | Kesinlik (dar) | Duyarlılık (geniş) | Duyarlılık (dar) | MRR (geniş) | MRR (dar) | Ortanca süre (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BM25 | 0,736 | 0,630 | 0,392 | 0,413 | 0,698 | 0,894 | 0,822 | 0,5 |
| Anlamsal | 0,678 | 0,592 | 0,355 | 0,378 | 0,665 | 0,875 | 0,824 | 53 |
| Hibrit (RRF) | 0,744 | 0,657 | 0,398 | 0,433 | 0,712 | 0,919 | 0,831 | 68 |
| Hibrit + rerank | 0,815 | 0,690 | 0,438 | 0,464 | 0,786 | 0,949 | 0,894 | 8.817 |

![Dört yöntemin NDCG@10 değeri ve sorgu süresi. Çizgiler %95 güven aralığını gösterir](results/grafikler/yontemler.png)

**Şekil 3.** Dört yöntemin NDCG@10 değeri ve sorgu süresi. Çizgiler %95 güven aralığını gösterir

**Tablo 16.** Yöntemlerin ikili karşılaştırması (NDCG@10, 60 sorgu, Holm düzeltmeli p)

| Karşılaştırma | NDCG@10 farkı | Sonucu değişen sorgu | Düzeltilmiş p | Sonuç |
|---|---:|---:|---:|---|
| BM25 → Anlamsal | −0,058 | 54 | 0,275 | Fark gösterilemedi |
| BM25 → Hibrit (RRF) | +0,008 | 50 | 0,534 | Fark gösterilemedi |
| BM25 → Hibrit + rerank | +0,079 | 49 | 0,001 | Hibrit + rerank daha iyi |
| Anlamsal → Hibrit (RRF) | +0,066 | 52 | 0,011 | Hibrit (RRF) daha iyi |
| Anlamsal → Hibrit + rerank | +0,137 | 53 | < 0,001 | Hibrit + rerank daha iyi |
| Hibrit (RRF) → Hibrit + rerank | +0,071 | 51 | 0,003 | Hibrit + rerank daha iyi |

En yüksek ortalama NDCG@10 değerini hibrit + rerank aldı (0,815); onu hibrit arama (0,744), BM25 (0,736) ve anlamsal arama (0,678) izledi.

**S1.** Hibrit arama anlamsal aramadan (fark +0,066; p = 0,011) daha iyi sıraladı. 60 sorguyla hibrit aramanın BM25'ten (fark +0,008; p = 0,534) farklı sıraladığı gösterilemedi.

**S3.** Yeniden sıralama hibrit aramadan (fark +0,071; p = 0,003) daha iyi sıraladı. Ortanca sorgu süresi hibrit aramada 68 ms, yeniden sıralamayla 8.817 ms oldu.

**İki eşik.** Kesinlik, duyarlılık ve MRR'nin en yüksek ortalaması iki eşikte de aynı yöntemdedir: hibrit + rerank. Bilinen ilgili ihalesi olmayan sorgu sayısı: geniş eşikte 0, dar eşikte 3. Bu sorgularda ilgili ölçüler bütün yöntemler için 0 sayılır.

**Tekrar.** Deney ikinci bir bilgisayarda (Apple M4 işlemci ve 16 GB bellek, modeller Apple GPU'sunda) aynı kod, veri, indeks ve puanlarla yeniden çalıştırıldı (`docs/results/tekrar`). Dört yöntemin NDCG@10 ortalaması en çok 0,001 değişti, Tablo 16'daki altı karşılaştırmanın sonucu aynı kaldı. Küçük farkların nedeni BM25'te eşit skor alan ihalelerdir: 60 sorgunun 51'inde ilk 10 ihale arasında eşit skorlular vardır ve bunların kendi aralarındaki sırası işlemciye göre değişebilir. Süre ise donanıma çok bağlıdır: yeniden sıralamanın ortanca süresi ikinci bilgisayarda 1.441 ms oldu.

**Tablo 17.** Sorgu türlerine göre NDCG@10

| Yöntem | Kelime eşleşmeli (20) | Anlamsal, hepsi (20) | Eş anlamlı (10) | Ortak kelimesiz (10) | Koşullu (20) |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,861 | 0,506 | 0,690 | 0,323 | 0,840 |
| Anlamsal | 0,816 | 0,450 | 0,630 | 0,270 | 0,769 |
| Hibrit (RRF) | 0,867 | 0,522 | 0,684 | 0,361 | 0,843 |
| Hibrit + rerank | 0,911 | 0,647 | 0,801 | 0,493 | 0,887 |

![Sorgu türlerine göre NDCG@10](results/grafikler/sorgu_turleri.png)

**Şekil 4.** Sorgu türlerine göre NDCG@10

**S2.** BM25'in ortalaması kelime eşleşmeli sorgularda 0,861, eş anlamlı sorgularda 0,690, ortak kelimesiz sorgularda 0,323 oldu. Anlamsal aramada aynı değerler sırasıyla 0,816, 0,630 ve 0,270. Hibrit aramanın, iki yöntemden o grupta iyi olanına göre farkı eş anlamlı sorgularda −0,006, ortak kelimesiz sorgularda +0,038 oldu. Bu gruplarda 10'ar sorgu olduğu ve test yapılmadığı için farklar yalnızca eğilim olarak yorumlanır.

Ortak kelimesiz sorguların puanları, aranan ihalenin bulunduğu anlamına gelmez. Sorgu yazılırken düşünülen hedef ihalenin ilk 10'a girdiği sorgu sayısı, eş anlamlı 10 sorguda BM25'te 8, anlamsal aramada 7, hibrit aramada 8 ve hibrit + rerank'te 9 oldu. Ortak kelimesiz 10 sorguda bu sayılar sırasıyla 0, 1, 0 ve 1'dir. Yani bu gruptaki puanlar çoğunlukla hedef dışındaki ihalelerden gelir. Bulunamayan 9 hedef havuza da girmediği için gruptaki NDCG@10 ve duyarlılık olduğundan yüksek çıkabilir (Bölüm 6.1.2).

### 7.2 RRF sabiti, yeniden sıralama derinliği ve modeli

Bu üç deneme aynı 60 sorguda yapıldığı ve istatistik testi içermediği için keşif niteliğindedir. En iyi görünen ayar o sorgulara özgü olabilir; bu yüzden ana karşılaştırmanın ayarları buradaki sonuçlara göre değiştirilmez. Tablolarda ana karşılaştırmada kullanılan ayar kalın yazılır.

**RRF sabiti.** *k* değeri hibrit aramada denenir, yeniden sıralama uygulanmaz.

**Tablo 18.** RRF sabitinin (k) etkisi

| k | NDCG@10 | Kesinlik (geniş) | Duyarlılık (geniş) | MRR (geniş) |
|---|---:|---:|---:|---:|
| 10 | 0,745 | 0,640 | 0,425 | 0,913 |
| 30 | 0,746 | 0,655 | 0,439 | 0,921 |
| **60** | **0,744** | **0,657** | **0,433** | **0,919** |
| 100 | 0,744 | 0,658 | 0,435 | 0,921 |

![RRF sabitinin (k) NDCG@10 üzerindeki etkisi](results/grafikler/rrf_k.png)

**Şekil 5.** RRF sabitinin (k) NDCG@10 üzerindeki etkisi

**Yeniden sıralama derinliği.** Hibrit aramanın ilk 10, 20, 30 veya 50 ihalesi yeniden sıralanır. Derinlik 10 iken yalnızca ilk 10 sonucun sırası değişir, listeye yeni ihale giremez.

**Tablo 19.** Yeniden sıralama derinliğinin etkisi

| Derinlik | NDCG@10 | Kesinlik (geniş) | Duyarlılık (geniş) | MRR (geniş) | Ortanca süre (ms) |
|---|---:|---:|---:|---:|---:|
| 10 | 0,765 | 0,657 | 0,433 | 0,926 | 2.933 |
| 20 | 0,806 | 0,675 | 0,455 | 0,951 | 6.177 |
| **30** | **0,815** | **0,690** | **0,464** | **0,949** | **8.817** |
| 50 | 0,814 | 0,688 | 0,472 | 0,940 | 14.177 |

![Yeniden sıralanan ihale sayısının NDCG@10'a ve süreye etkisi](results/grafikler/rerank_derinligi.png)

**Şekil 6.** Yeniden sıralanan ihale sayısının NDCG@10'a ve süreye etkisi

**Yeniden sıralama modeli.** İki çok dilli cross-encoder karşılaştırılır. `bge-reranker-v2-m3` 24 katmanlıdır. `mmarco-mMiniLMv2-L12-H384-v1` 12 katmanlı, çok daha küçük bir modeldir ve MS MARCO'nun makine çevirisiyle hazırlanan mMARCO verisiyle [28] eğitilmiştir. Bu verideki diller arasında Türkçe yoktur.

**Tablo 20.** İki yeniden sıralama modelinin karşılaştırması

| Model | NDCG@10 | Kesinlik (geniş) | Duyarlılık (geniş) | MRR (geniş) | Ortanca süre (ms) |
|---|---:|---:|---:|---:|---:|
| **`bge-reranker-v2-m3`** | **0,815** | **0,690** | **0,464** | **0,949** | **8.817** |
| `mmarco-mMiniLMv2-L12-H384-v1` | 0,732 | 0,622 | 0,408 | 0,895 | 828 |

![İki yeniden sıralama modelinin NDCG@10 değeri ve sorgu süresi](results/grafikler/rerank_modeli.png)

**Şekil 7.** İki yeniden sıralama modelinin NDCG@10 değeri ve sorgu süresi

*k* değiştikçe NDCG@10 0,744 ile 0,746 arasında kaldı (en büyük fark 0,002). Derinlik 10'dan 50'ye çıkarken NDCG@10 0,765 değerinden 0,814 değerine, ortanca süre 2.933 ms'den 14.177 ms'ye geldi. İki modelden `bge-reranker-v2-m3` daha yüksek NDCG@10 aldı (0,815; diğeri 0,732) ve daha yavaştır (yaklaşık 10,6 kat).

### 7.3 Gövdeleme deneyi

Bölüm 4.1.1'deki üç seçenek aynı 60 sorgu ve aynı ilgililik puanlarıyla, hem tek başına BM25'te hem hibrit aramada karşılaştırılır. Hibrit aramada yalnızca BM25 indeksi değişir, anlamsal arama aynı kalır. NDCG@10 farkları ana deneydeki testle sınanır; iki aramadaki üçer ikilinin altı p değeri birlikte düzeltilir.

**Tablo 21.** Gövdeleme seçeneklerinin 60 sorgudaki ortalaması (MRR geniş eşikle)

| Arama | Gövdeleme | NDCG@10 | Kesinlik@10 | Duyarlılık@10 | MRR@10 |
|---|---|---:|---:|---:|---:|
| BM25 | `none` | 0,690 | 0,588 | 0,381 | 0,872 |
| BM25 | `snowball` | 0,737 | 0,628 | 0,413 | 0,902 |
| BM25 | `prefix5` | 0,763 | 0,667 | 0,430 | 0,897 |
| Hibrit | `none` | 0,720 | 0,642 | 0,412 | 0,894 |
| Hibrit | `snowball` | 0,744 | 0,652 | 0,427 | 0,919 |
| Hibrit | `prefix5` | 0,739 | 0,650 | 0,423 | 0,895 |

Kesinlik ve duyarlılık da geniş eşikle verilmiştir. `snowball` satırları ana deneydekiyle aynı ayarlardır; BM25 satırındaki küçük fark (0,737 ve 0,736), iki bilgisayarda eşit puanlı ihalelerin farklı sıralanmasından gelir. Dar eşiğin değerleri `docs/results/govdeleme/summary.csv` dosyasındadır.

**Tablo 22.** Gövdeleme seçeneklerinin ikili karşılaştırması (NDCG@10, 60 sorgu, Holm düzeltmeli p)

| Arama | Karşılaştırma (A → B) | Ortalama fark (B − A) | B daha iyi / kötü / aynı | Düzeltilmiş p |
|---|---|---:|---:|---:|
| BM25 | `none` → `snowball` | +0,047 | 22 / 15 / 23 | 0,141 |
| BM25 | `none` → `prefix5` | +0,074 | 27 / 13 / 20 | 0,013 |
| BM25 | `snowball` → `prefix5` | +0,026 | 25 / 11 / 24 | 0,123 |
| Hibrit | `none` → `snowball` | +0,024 | 20 / 14 / 26 | 0,460 |
| Hibrit | `none` → `prefix5` | +0,019 | 23 / 20 / 17 | 0,796 |
| Hibrit | `snowball` → `prefix5` | −0,005 | 18 / 21 / 21 | 0,812 |

Tek başına BM25'te `prefix5`, gövdeleme yapılmamasından daha iyi sonuç verdi: NDCG@10 0,690'dan 0,763'e çıktı (fark 0,074, düzeltilmiş p = 0,013). Diğer beş karşılaştırmada 60 sorguyla fark gösterilemedi. `prefix5` ortalamada `snowball`'dan da yüksektir, ancak bu fark da gösterilemedi (p = 0,123).

Hibrit aramada üç seçenek birbirine yakındır ve hiçbir ikili arasında fark gösterilemedi. Gövdelemenin ortalamaya katkısı BM25'tekinden küçüktür. Bunun olası nedeni, BM25'in ek farkı yüzünden kaçırdığı ihalelerin bir kısmını anlamsal aramanın zaten bulmasıdır.

Farkın kaynağı "yazıcı toneri" (q04) sorgusunda açıkça görülür. Gövdeleme yapılmayınca "toneri", ihalelerdeki "TONER" kelimesiyle eşleşmez ve ilk 10'a başlığında toner geçen hiçbir ihale girmez (NDCG@10 0,298). `snowball` "toner" kelimesini eşleştirir ama "yazıcı"yı "yazıç" yaptığı için "YAZICILAR İÇİN TONER ALIMI" başlığını tam yakalayamaz (0,629). `prefix5` iki kelimeyi de eşleştirir (0,958).

Sistemde deneyden önce seçilen `snowball` kullanılmaya devam edildi ve ana deney de onunla yapıldı. `prefix5`'in ona üstünlüğü gösterilemedi; ayrıca aynı 60 sorguya bakarak ayar değiştirmek sonuçları olduğundan iyi gösterebilirdi.

### 7.4 Soru-cevap deneyi

Bu deney S5'i inceler ve iki soruyu cevaplar: Cevap doğru mu? Gösterilen kaynak o bilgiyi gerçekten içeriyor mu?

#### 7.4.1 Sorular

**Tablo 23.** Soru-cevap deneyindeki 20 soru

| Tür | Ölçtüğü beceri | Örnek | Soru |
|---|---|---|---:|
| Tek ihale | Bir ihaledeki bilgiyi bulma | "Torf alımı ihalesini hangi birim açtı?" | 8 |
| Birden çok ihale | Uyan 2–4 ihalenin hepsini yazma | "Palmiye kırmızı böceği için hangi tarihlerde ihale yapıldı?" | 4 |
| Farklı kelimelerle | Soruda veridekinden farklı kelimeler kullanılsa da bulma | "Yangın tüpü dolumu…" → "yangın söndürme cihazları dolum hizmeti" | 4 |
| Cevabı veride yok | Bilgi uydurmama | "Işık robotu alımı ihalesini hangi firma kazandı?" | 4 |

Soruları bir yapay zekâ aracı önerdi, Efe doğru cevaplarıyla birlikte onayladı. 18 sorunun konusu veriden rastgele çekilen ihalelerden, 2 sorununki veride hiç geçmeyen işlerden seçildi. Yönerge geliştirilirken kullanılan sorular deneye alınmadı.

Sorular, doğru cevaplar ve puanlama kuralı, sistem bu sorularla çalıştırılmadan önce depoya kaydedildi (commit `19ab17e`). Böylece hiçbiri sistemin cevaplarına bakılarak değiştirilmedi.

#### 7.4.2 Yöntem

Sorular, arayüzün kullandığı `/api/ask` adresine birer kez soruldu. Ayarlar Bölüm 5'teki gibidir: `hybrid_rerank`, 5 kaynak, `qwen3:8b`, 2.262 ihale. Modelin belleğe yüklenmesi ilk sorunun süresine eklenmesin diye önce, sonuçlara katılmayan bir ısınma sorusu soruldu. Modelin sürümü, yönerge ve veri özetleri cevaplarla birlikte kaydedildi. Deney `backend/eval/rag_experiment.py` ile yeniden çalıştırılabilir.

Cevapları Efe şu kurala göre elle puanladı:

**Tablo 24.** Cevapların puanlama kuralı

| Ölçüt | Puan | Anlamı |
|---|---:|---|
| Doğruluk | 2 | Doğru cevaptaki bilgilerin hepsi var, yanlış bilgi yok |
| | 1 | Bir kısmı eksik veya yanında yanlış bilgi var |
| | 0 | Doğru bilgi hiç yok; cevabı veride olmayan soruda bilgi uydurulmuş |
| Kaynak | 1 | Cevaptaki her bilgi, yanında numarası yazan ihalede var |
| | 0 | Numara eksik veya yanlış |

Elle verilen puanların yanında iki değer kodla hesaplandı. *İhale bulundu*, doğru ihalelerin kaçının ilk 5 sonuçta olduğunu; *ihale gösterildi*, kaçının cevapta kaynak gösterildiğini sayar. Bu iki değer, bir hatanın aramadan mı yoksa cevap üretiminden mi geldiğini ayırmaya yarar.

Tam doğru cevap oranı, %95 Wilson güven aralığıyla [26] verildi:

$$
\frac{\hat p+\frac{z^2}{2n}\pm z\sqrt{\frac{\hat p(1-\hat p)}{n}+\frac{z^2}{4n^2}}}{1+\frac{z^2}{n}}
$$

Burada *p̂* tam doğru cevap oranı, *n* soru sayısı, *z* = 1,96'dır. Yaygın kullanılan basit (Wald) aralık az sayıda gözlemde güvenilir değildir; küçük örneklemlerde Wilson aralığı önerilir [29].

#### 7.4.3 Sonuçlar

**Tablo 25.** Soru-cevap deneyinin sonuçları

| Soru türü | Soru | Tam doğru | Kısmen | Yanlış | Kaynağı doğru | İhale bulundu | İhale gösterildi | Süre (sn) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Tek ihale | 8 | 8 | 0 | 0 | 8/8 | 8/8 | 8/8 | 11,8 |
| Birden çok ihale | 4 | 4 | 0 | 0 | 4/4 | 12/12 | 12/12 | 14,7 |
| Farklı kelimelerle | 4 | 3 | 0 | 1 | 4/4 | 5/7 | 5/7 | 12,4 |
| Cevabı veride yok | 4 | 4 | 0 | 0 | - | - | - | 14,1 |
| **Toplam** | **20** | **19** | **0** | **1** | **16/16** | **25/27** | **25/27** | **13,0** |

20 sorunun 19'u tam doğru cevaplandı (%95; %95 güven aralığı %76–%99). Tablodan üç sonuç çıkar:

- **Kaynak numaraları doğru.** Kaynak gösteren 16 cevabın hepsinde numara, bilginin yazdığı ihaleyi gösteriyor.
- **Bilgi uydurulmadı.** Cevabı veride olmayan 4 soruda sistem bilginin bulunmadığını söyledi. Bunların ikisinde ihale veride vardı ama sorulan firma veya bedel yoktu, ikisinde konu veride hiç geçmiyordu.
- **Kayıp aramada oldu.** Model, önüne gelen 25 doğru ihalenin hepsini kaynak gösterdi. Eksik kalan 2 ihale ilk 5 sonuca hiç girmedi.

#### 7.4.4 Hata analizi

Tek yanlış cevap "Başıboş köpeklerin toplanması için hangi tarihlerde ihale yapıldı?" sorusundadır. Doğru cevap üç tarihtir. Sistem üç ihaleden yalnızca birini ilk 5'te buldu ve tarih yerine o ihalenin adını yazdı. Üç ihalenin her aşamadaki sırası:

**Tablo 26.** Üç doğru ihalenin her aşamadaki sırası

| İhale tarihi | BM25 | Anlamsal | Hibrit (RRF) | Hibrit + rerank |
|---|---:|---:|---:|---:|
| 01.09.2023 | 16 | 2 | 2 | 9 |
| 07.01.2025 | bulunamadı | 11 | 24 | 16 |
| 11.06.2026 | bulunamadı | 1 | 12 | 4 |

Soruda "başıboş köpeklerin toplanması", veride "sahipsiz hayvanların yakalama, nakil ve tedavi hizmeti" yazar. Anlamsal arama bu farkı aştı ve iki ihaleyi ilk iki sıraya koydu. BM25 en çok 200 aday döndürür, ancak puanı sıfır olan ihaleyi hiç listelemez. Bu soruda yalnızca 16 ihale buldu. İki doğru ihale, soruyla ortak kelimeleri olmadığı için bu listede yoktur; üçüncüsü yalnızca adındaki "sokak köpeği" sayesinde 16. ve son sıradadır.

RRF iki listede de geçen ihaleleri öne çıkarır. Yalnızca anlamsal aramada 1. olan ihale 1/61 ≈ 0,016 puan alır. BM25'te 8., anlamsal aramada 21. olan köpek maması alımı ise 1/68 + 1/81 ≈ 0,027 puanla öne geçer. Yeniden sıralama modeli de adında "köpek" geçen mama alımlarını üstte bıraktı ve ilk 5 sonucun dördü mama alımı oldu. Bu soruda yalnızca anlamsal arama kullanılsaydı üç ihaleden ikisi ilk 5'e girerdi; yani birleştirme her sorguda kazandırmaz. Yöntemlerin genel karşılaştırması Bölüm 7.1'dedir.

İkinci hata üretimdedir. Bulunan ihalenin tarihi modele verilen metinde yazdığı halde model tarihi değil ihalenin adını yazdı.

Sistem bu sonuca göre değiştirilmedi. Aynı sorularla hem ayar yapıp hem ölçüm yapmak, sonucu olduğundan iyi gösterirdi.

Bu cevaba ilk puanlamada yanlışlıkla 2 verilmişti. Kodla hesaplanan "ihale bulundu" değeri (5/7) puanla uyuşmadığı için fark edildi ve kurala göre 0 olarak düzeltildi.

#### 7.4.5 Süre

Bir soru ortalama 13,0 saniyede cevaplandı (en az 8,2, en çok 17,6 saniye; Apple M4, 16 GB bellek). Aynı bilgisayarda aynı 20 soru yalnızca arama motoruna sorulduğunda arama ortalama 1,6 saniye sürdü. Yani sürenin yaklaşık sekizde yedisi cevabın üretilmesinde geçer. Cevabın yazıldıkça gösterilmesi bu yüzden önemlidir: kullanıcı bulunan ihaleleri iki saniyeden kısa sürede görür.

#### 7.4.6 Sınırlılıklar

- **Küçük örneklem:** 20 soruyla güven aralığı geniştir, gerçek başarı %76 kadar düşük de olabilir. Türlerde 4–8 soru olduğu için türler arasındaki farklar kesin sonuç gibi yorumlanmamalıdır.
- **Tek değerlendiren:** Cevapları sistemi geliştiren kişi, doğru cevabı görerek puanladı. İkinci bir kişi bağımsız puanlama yapmadı.
- **Soruların kaynağı:** Sorular gerçek kullanıcılardan gelmedi ve hepsi tarih, kayıt numarası, birim, usul gibi kısa bir bilgi istiyor. Yorum veya karşılaştırma isteyen sorular denenmedi.
- **Tek çalıştırma:** Her soru bir kez soruldu. Sıcaklık 0 olmadığı için cevaplar yeni bir çalıştırmada küçük farklar gösterebilir.
- **RAG'in katkısı ayrı ölçülmedi:** Aynı modelin kaynak verilmeden vereceği cevaplarla veya başka bir dil modeliyle karşılaştırma yapılmadı.

## 8. Tartışma

### 8.1 Araştırma sorularının cevapları

Yorumlar sonuçlara göre seçilmesin diye aşağıdaki kurallar arama deneylerinden önce yazıldı ve depoya kaydedildi (commit `04f0c86`).

- **Fark ne zaman var sayılır:** Dört ana yöntem veya üç gövdeleme seçeneği arasında fark olduğu, yalnızca Holm düzeltmeli p değeri 0,05'in altındaysa söylenir. Farkın büyüklüğü de yazılır.
- **Fark gösterilemezse:** "Yöntemler eşit" denmez, "60 sorguyla fark gösterilemedi" denir.
- **Test yapılmayan yerler:** 10 sorguluk gruplarda ve RRF sabiti, derinlik, model denemelerinde istatistik testi yoktur. Buradaki ortalamalar yalnızca eğilim olarak yorumlanır.
- **İki eşik:** Kesinlik, duyarlılık ve MRR'de geniş ve dar eşik farklı yöntemleri öne çıkarırsa ikisi de yazılır. Hangisinin esas alınacağına 6.3'teki kurala göre karar verilir.

**Tablo 27.** Araştırma sorularının cevapları

| Soru | Cevap |
|---|---|
| S1 | Hibrit arama anlamsal aramadan (fark +0,066; p = 0,011) daha iyi sıraladı. 60 sorguyla hibrit aramanın BM25'ten (fark +0,008; p = 0,534) farklı sıraladığı gösterilemedi. |
| S2 | Eş anlamlı sorgularda BM25 0,690, anlamsal arama 0,630, hibrit arama 0,684 ve hibrit + rerank 0,801. Ortak kelimesiz sorgularda BM25 0,323, anlamsal arama 0,270, hibrit arama 0,361 ve hibrit + rerank 0,493; bu değerler olduğundan yüksek olabilir, çünkü 10 sorgunun 9'unda hedef ihaleyi hiçbir yöntem üst sıralara getiremedi ve bu ihaleler puanlanmadı. Gruplarda 10'ar sorgu olduğu için sonuçlar yalnızca eğilim gösterir. |
| S3 | Yeniden sıralama hibrit aramadan (fark +0,071; p = 0,003) daha iyi sıraladı. Ortanca sorgu süresi hibrit aramada 68 ms, yeniden sıralamayla 8.817 ms oldu. |
| S4 | BM25'te evet: `prefix5`, gövdelemesiz aramaya göre NDCG@10'u 0,690'dan 0,763'e çıkardı (düzeltilmiş p = 0,013). `snowball` ile diğer seçenekler arasında ve hibrit aramada 60 sorguyla fark gösterilemedi. |
| S5 | 20 sorunun 19'u tam doğru cevaplandı (%95 güven aralığı %76–%99). Kaynak gösteren 16 cevabın hepsinde numara, bilginin yazdığı ihaleyi gösteriyor. |
| S6 | LLM ile ortak insan puanı arasındaki uyum orta düzeydedir (kappa 0,47; ağırlıklı kappa 0,65; %95 güven aralığı 0,51–0,77). LLM'in 2 puanı güvenilirdir (33 çiftin 30'unda insan puanı da 2), 1 puanı fazla cömert değildir (33 çiftin 8'inde insan puanı 0). LLM insanlardan daha katıdır: 0 verdiği 33 çiftin 11'inde insan puanı 1 veya 2 oldu. LLM'in bir üye kadar tutarlı olduğu söylenemez. |

### 8.2 Yöntemlerin zayıf kaldığı yerler

Hibrit arama her sorguda kazandırmaz. NDCG@10 değeri 60 sorgunun 14 tanesinde hem BM25'i hem anlamsal aramayı geçti, 11 tanesinde ikisinden iyi olanla aynı kaldı, 35 tanesinde iyi olanın altına indi.

**Birleştirmenin kaybettirdiği sorgu.** "kesintisiz güç kaynağı batarya alımı" (q29) sorgusunda NDCG@10 BM25'te 0,751, hibrit aramada 0,441 oldu. BM25, adında "kesintisiz güç kaynağı" geçen üç ihaleyi ilk üç sıraya koydu. Anlamsal arama aynı ihaleleri ancak 50. sıradan sonra getirdi. RRF iki listeye eşit ağırlık verdiği için iki listede de üst sıralarda olan ilgisiz ihaleler öne geçti: birinci sıraya bir kesim makinesi alımı çıktı, doğru ihaleler 4, 5 ve 7. sıraya düştü. Yeniden sıralama üçünü yeniden ilk üç sıraya taşıdı (NDCG@10 0,823).

**Hiçbir yöntemin iyi sıralayamadığı sorgu.** "bilgisayar virüs koruma programı lisansı" (q09) sorgusunda en yüksek NDCG@10 değeri 0,241 oldu. Veride "kurumsal antivirüs yazılımı lisans ve destek paketi" adlı altı ihale vardır. BM25 hiçbirini bulamadı: "virüs" ile "antivirüs" farklı terimlerdir, Snowball da "lisansı" kelimesini "lisans" yapamaz. Anlamsal arama altısını 12 ile 52. sıralar arasında getirdi. Tek listede yer aldıkları için birleştirmede hepsi ilk 30'un dışında kaldı ve yeniden sıralama onları hiç görmedi. `prefix5` seçeneğinde "lisans" ve "lisansı" aynı terime dönüştüğü için BM25 altısını da ilk 30'da bulur.

**Bütün yöntemlerin kaçırdığı ihaleler.** Ortak kelimesiz 10 sorgunun 9'unda hedef ihale hiçbir yöntemin ilk 10 sonucuna girmedi. Ortak kelime olmadığı için BM25 bu ihaleleri bulamaz. Anlamsal arama da onları 46. ile 1.176. sıralar arasında bıraktı. Dört yöntemin de 0 aldığı tek sorgu olan "cenazeler için sentetik sanduka" (q30) bunlardan biridir. Veride bu sorguya uyan üç "Polyester Tabut Alımı" ihalesi vardır; anlamsal arama üçünü de 300. sıradan sonraya koydu. Metinler küçük harfle verildiğinde aynı ihaleler 22 ile 35. sıralar arasına çıktı (aşağıdaki ek deneme). Benzer biçimde q29 sorgusuna uyan "KGK Cihazları İçin Akü Alımı" ihalesini hiçbir yöntem üst sıralara getiremedi, çünkü KGK kesintisiz güç kaynağının kısaltmasıdır. Bu ihaleler havuza girmediği için puanlanmadı. Bu yüzden gerçek NDCG ve duyarlılık ölçülenden düşük olabilir (Tablo 28).

**Büyük harfin etkisi.** Üç örnekte de anlamsal arama doğru ihaleleri gerilerde bıraktı. Bunun bir nedeni yazım biçimidir: ihalelerin %87'sinin başlığı büyük harflidir ve E5 bu metinleri olduğu gibi okur. Model büyük harfli Türkçe kelimeleri daha çok parçaya böler: "KESİNTİSİZ GÜÇ KAYNAĞI ALIMI" 13, küçük harfli hali 7 parçadır. Ana deneyden sonra yapılan ek denemede metinler E5'e küçük harfle verildi. NDCG@10 anlamsal aramada 0,678'den 0,779'a, hibrit aramada 0,744'ten 0,772'ye çıktı; hibrit + rerank'te belirgin bir kazanç görülmedi. Yukarıdaki 9 hedef ihalenin 3'ü de anlamsal aramanın ilk 10 sonucuna girdi. Yeni listelerdeki puanlanmamış ihaleler, bu 3 ihale dahil, ilgisiz sayıldığı için bu değerler yaklaşıktır. Ana sonuçlar bu denemeye göre değiştirilmedi.

Birleştirmede benzer bir kayıp, soru-cevap deneyindeki tek yanlış cevapta da görülür (Bölüm 7.4). "Başıboş köpeklerin toplanması" sorusunda anlamsal arama, üç doğru ihaleden ikisini ilk iki sıraya koydu. Bunlardan birinci sıradaki ihalenin soruyla ortak kelimesi olmadığı için BM25 onu hiç bulamadı ve ihale birleştirmede 12. sıraya düştü. Yeniden sıralamadan sonra ilk beşte yalnızca bir doğru ihale kaldı.

### 8.3 Sonuçların geçerliliği

**Tablo 28.** Sonuçları etkileyebilecek sınırlar ve alınan önlemler

| Sınır | Sonucu nasıl etkileyebilir? | Alınan önlem |
|---|---|---|
| İlgililik puanlarını LLM verir | Model insanlardan daha katı puanladı; bu, BM25'i olduğundan biraz kötü göstermiş olabilir | 99 çifti üç kişi puanladı; biri ChatGPT'nin değerlendirmesini önceden gördüğü için uyum onsuz da hesaplandı; ikili ölçüler iki eşikle verildi (6.1, 6.3) |
| Yalnızca havuzdaki ihaleler puanlanır | Hiçbir yöntemin bulamadığı ilgili ihaleler bilinmez, NDCG ve duyarlılık olduğundan yüksek çıkabilir; ortak kelimesiz 10 sorgunun 9'unda hedef ihale havuzda yoktur | Havuz 18 arama ayarından kurulur; ölçülen sonuçlarda puansız ihale kalırsa kod sonuç yazmaz; hedefin bulunup bulunmadığı ayrıca sayılır (6.1, 6.2, 7.1) |
| 60 sorgu var, iki alt grupta 10'ar sorgu | Küçük farklar gösterilemeyebilir, alt gruplardaki farklar rastlantı olabilir | Yöntemler aynı sorgularda eşleştirilmiş testle karşılaştırılır; alt gruplar yalnızca eğilim olarak yorumlanır (6.2) |
| Sorguları ekip üyeleri ve yapay zekâ aracı hazırladı | Gerçek kullanıcıların aramalarını temsil etmeyebilir | Sorguların arama sonuçlarına bakılmadan yazılması kararlaştırıldı, sorgular puanlamadan önce donduruldu (6.1) |
| Farklı ayarlar da aynı 60 sorguda denenir | En iyi görünen ayar o sorgulara özgü olabilir | Ana karşılaştırma önceden belirlenen ayarlarla yapılır (RRF sabiti 60, derinlik 30); diğer denemeler keşif sayılır (7.2) |
| Yeniden sıralama yalnızca hibrit aramadan sonra denendi | Birleştirme yapılmadan, yalnızca anlamsal aramanın yeniden sıralanmasının nasıl sonuç vereceği bilinmiyor | Yeniden sıralamanın katkısı yalnızca hibrit aramaya göre yorumlanır (7.1) |
| Soru-cevap deneyinde 20 soru ve tek değerlendiren var | Gerçek başarı %76 kadar düşük olabilir | Güven aralığı verildi; sorular, doğru cevaplar ve puanlama kuralı deneyden önce kaydedildi (7.4) |
| İhale başlıklarının %87'si büyük harflidir; E5 ve yeniden sıralama modeli metni olduğu gibi okur | Anlamsal ve hibrit aramanın sonuçları olabileceğinden düşük çıkabilir | Etkisi ek denemeyle ölçüldü; ana deney, sonuçlar görüldükten sonra değiştirilmedi (8.2) |
| Veri tek belediyenin kısa kayıtlarıdır | Başka kurumlara ve uzun ihale metinlerine genellenemez | Sonuçlar bu kapsamla sınırlı yorumlanır (2) |

## 9. Sonuç

Bu çalışmada, 2.262 İzmir ihalesinde dört yöntemle arama yapan, yöntemleri yan yana gösteren ve soruları kaynak göstererek cevaplayan bir sistem kuruldu. En yüksek ortalama NDCG@10 değerini hibrit + rerank aldı (0,815); onu hibrit arama (0,744), BM25 (0,736) ve anlamsal arama (0,678) izledi. Hibrit arama anlamsal aramadan (fark +0,066; p = 0,011) daha iyi sıraladı. 60 sorguyla hibrit aramanın BM25'ten (fark +0,008; p = 0,534) farklı sıraladığı gösterilemedi. Yeniden sıralama hibrit aramadan (fark +0,071; p = 0,003) daha iyi sıraladı. Ortanca sorgu süresi hibrit aramada 68 ms, yeniden sıralamayla 8.817 ms oldu. Sorguyla hiç ortak kelimesi olmayan ihalelerde ise yöntemlerin hepsi zayıf kaldı: 10 sorgunun 9'unda hiçbiri hedef ihaleyi ilk 10'a getiremedi.

Sıralamanın kalitesi önemliyse hibrit + rerank önerilir; karşılığında her sorguda daha uzun beklenir. Sonucun hemen gelmesi gerekiyorsa BM25 veya hibrit arama kullanılabilir. BM25 en hızlı yöntemdir ve yapay zekâ modeli gerektirmez. Anlamsal aramanın tek başına kullanılması önerilmez, çünkü hibrit arama buna yakın bir sürede daha iyi sıralar.

Soru-cevap bölümü 20 soruluk deneyde 19 soruyu tam doğru cevapladı ve bilgi veride yokken uydurma yapmadı.

Arama yöntemlerinin karşılaştırması, bir dil modelinin verdiği ilgililik puanlarına dayanır. 99 çiftte modelin üç kişinin ortak puanıyla uyumu orta düzeyde çıktı (kappa 0,47; ağırlıklı kappa 0,65; %95 güven aralığı 0,51–0,77). Modelin 2 puanı güvenilirdir, ama model insanlardan daha katıdır: 0 verdiği 33 çiftin 11'inde insan puanı 1 veya 2 oldu. Esas alınan hesapta, yani yalnızca kör puanlayan iki üyeyle, modelin bir üye kadar tutarlı olduğu söylenemez (Bölüm 6.3.3). Yine de 2 ve 1 puanları önceden yazılan ölçütleri karşıladığı için bu puanlar yöntemleri karşılaştırmakta kullanılabilir; duyarlılık değerleri ise kesin sayılmamalıdır.

Çalışma şu yönlerde geliştirilebilir:

- **Veri:** Başka kurumların ihaleleri ve şartname metinleri eklenerek sonuçların orada da geçerli olup olmadığı görülebilir.
- **Sorgular:** Gerçek kullanıcı aramalarından daha büyük bir test seti kurulabilir.
- **Puanlama:** Daha çok çift, sistemi geliştirmeyen kişilerce kör olarak puanlanabilir. Yönergeye koşula uymayan ihaleler için örnekler eklenebilir (Bölüm 6.3.4).
- **Metin hazırlığı:** İhale metinleri E5'e küçük harfle verilebilir. Ek denemede bu, anlamsal aramanın NDCG@10 ortalamasını 0,678'den 0,779'a çıkardı (Bölüm 8.2). Kesin sonuç için havuz ve puanlar yeni indeksle yeniden hazırlanmalı, yöntemler baştan karşılaştırılmalıdır.
- **Sorgu genişletme:** "KGK" gibi kısaltmaları ve "sanduka" ile "tabut" gibi eş anlamlıları sorguya ekleyen küçük bir sözlük denenebilir (Bölüm 8.2).
- **Birleştirme:** RRF, iki yönteme her sorguda eşit ağırlık verir. Sorgudaki kelimeler veride az geçiyorsa anlamsal aramaya daha çok ağırlık vermek denenebilir. Yalnızca anlamsal aramanın sonuçları da yeniden sıralanırsa birleştirmenin katkısı ayrıca ölçülebilir.
- **Modeller:** E5 ve yeniden sıralama modeli Türkçe ihale metinleriyle eğitilebilir.
- **Soru-cevap:** Cevaptaki bilginin gösterilen ihalede gerçekten yazıp yazmadığı kodla denetlenebilir. "Kaç ihale yapıldı?" gibi soruların cevabı dil modeline yazdırılmak yerine doğrudan veriden sayılabilir.

## 10. Ekip ve katkılar

**Tablo 29.** Üyelerin yaptığı işler

| Üye | Yaptığı işler |
|---|---|
| Enes Gülenç | **Modül:** İzmir verisinin indirilmesi ve hazırlanması, Türkçe ön işleme, BM25. **Arayüz:** arama ekranı. **Değerlendirme:** havuzlama, LLM ile puanlama ve kör puanlama dosyalarının kodu, gövdeleme deneyi. **Test verisi:** q01–q20 sorguları, 99 çiftin kör puanlanması. **Belgeler:** raporun veri seti, BM25, test seti ve gövdeleme bölümleri. **İnceleme:** Efe'nin PR'larının incelenip onaylanması (PR 6–9, 12, 15, 17, 19–22, 24, 26, 27). |
| Hikmet Özdemir | **Modül:** E5 ve FAISS ile anlamsal erişim, RRF, cross-encoder ile yeniden sıralama, dört modlu arama motoru. **Arayüz:** dört yöntemi yan yana gösteren karşılaştırma ekranı. **Değerlendirme:** P@10, R@10, NDCG@10 ve MRR; ana yöntem karşılaştırması, Wilcoxon ve Holm testleri, RRF k, yeniden sıralama derinliği ve model deneylerinin kodu; tek koşuda iki eşik, rapor tabloları ve veri/indeks doğrulama. **Test verisi:** q21–q40 sorguları, 99 çiftin puanlanması. **Belgeler:** anlamsal ve hibrit yöntem ile değerlendirme bölümlerinin rapor taslağı, deney çalıştırma adımları. **İnceleme:** Enes'in BM25, veri, etiketleme, gövdeleme ve sorgu PR'ları ile Efe'nin rapor ve Windows kurulumu PR'ları (PR 3, 4, 10, 11, 16, 18, 24, 26, 29). |
| Efe Dizici | **Modül:** kaynak gösteren soru-cevap, API, arayüzün ortak iskeleti ve soru-cevap ekranı. **Değerlendirme:** insan-LLM uyumu ve sonuç grafikleri, LLM ile puanlamanın çalıştırılması, büyük harf denemesi, RAG deneyinin yürütülmesi ve 20 cevabın elle puanlanması. **Test verisi:** q41–q60 sorguları ve 20 RAG sorusu, 99 çiftin kör puanlanması. **Belgeler:** README'nin bir bölümü; raporun mimari, soru-cevap, RAG deneyi ve insan-LLM uyumu bölümleri, ortak bölümlerin ilk taslağı. **İnceleme:** Hikmet'in altı, Enes'in iki PR'ının incelenip onaylanması (PR 2, 5, 13, 14, 23, 25, 28, 30). Önerileri üzerine arama ayarları ortak ayar dosyasına taşındı, arama ekranındaki yöntem adı karşılaştırma ekranıyla eşleştirildi ve q32 sorgusu düzeltildi. |

### Yapay zekâ kullanımı

Projede yapay zekâdan yardım alındı. Her üye kendi işinde nasıl yararlandığını yazar:

- **Enes:** Kod, test ve rapor taslaklarının hazırlanmasında, hata ayıklamada ve PR incelemelerinde yapay zekâ aracından (Claude) yoğun biçimde yararlandı. q01–q20 adaylarını araç önerdi, Enes seçip onayladı.
- **Hikmet:** Modül geliştirme, test senaryoları, sorgu adayları, metin taslağı ve kod incelemesinde yapay zekâ desteği kullandı. Gerçek ölçümler ve etiketler hazır olmadan sonuç üretmedi. 99 çifti kendisi puanladı; puanlamadan önce ChatGPT'nin değerlendirmesini görmüştü ve üç çiftte ölçütleri netleştirmek için ona danıştı (Bölüm 6.1.4).
- **Efe:** Modüllerini geliştirirken ve rapor bölümlerini yazarken yapay zekâdan yardım aldı. Yapay zekâ kod ve metin taslaklarına, hata ayıklamaya, kontrollere ve PR incelemelerine katkıda bulundu; önerilerden hangilerinin kullanılacağına Efe karar verdi. Sistemi kendi bilgisayarında kurdu, testleri çalıştırdı, RAG deneyini yürüttü ve 20 cevabı elle puanladı. Test sorgularını ve RAG sorularını onayladı, ekip arkadaşlarının sekiz PR'ını inceledi ve kendi işini PR'larla ekip incelemesine sundu.

Bunun dışında iki dil modeli sistemin parçasıdır: `gemma3:12b` ilgililik puanlarını verir, `qwen3:8b` soruları cevaplar.

## Kaynaklar

1. Furnas, G. W., Landauer, T. K., Gomez, L. M. ve Dumais, S. T. (1987). The Vocabulary Problem in Human-System Communication. *Communications of the ACM*, 30(11), 964–971. https://doi.org/10.1145/32206.32212
2. Thakur, N., Reimers, N., Rücklé, A., Srivastava, A. ve Gurevych, I. (2021). BEIR: A Heterogenous Benchmark for Zero-shot Evaluation of Information Retrieval Models. *NeurIPS 2021 Datasets and Benchmarks Track*. https://arxiv.org/abs/2104.08663
3. İzmir Büyükşehir Belediyesi. *Sonuçlanan İhale Bilgileri* (CC BY 4.0). Erişim: 27 Aralık 2026. https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri
4. Kapusuz Çilden, E. *Turkish stemming algorithm*. Snowball. https://snowballstem.org/algorithms/turkish/stemmer.html
5. Can, F., Koçberber, S., Balçık, E., Kaynak, C., Öcalan, H. Ç. ve Vursavaş, O. M. (2008). Information retrieval on Turkish texts. *Journal of the American Society for Information Science and Technology*, 59(3), 407–421. https://doi.org/10.1002/asi.20750
6. Robertson, S. ve Zaragoza, H. (2009). The Probabilistic Relevance Framework: BM25 and Beyond. *Foundations and Trends in Information Retrieval*. https://doi.org/10.1561/1500000019
7. Lù, X. H. (2024). BM25S: Orders of magnitude faster lexical search via eager sparse scoring. https://arxiv.org/abs/2407.03618
8. Wang, L., Yang, N., Huang, X., Yang, L., Majumder, R. ve Wei, F. (2024). Multilingual E5 Text Embeddings: A Technical Report. https://arxiv.org/abs/2402.05672
9. Douze, M., Guzhva, A., Deng, C. ve diğerleri (2024). The Faiss library. https://arxiv.org/abs/2401.08281
10. Cormack, G. V., Clarke, C. L. A. ve Buettcher, S. (2009). Reciprocal rank fusion outperforms condorcet and individual rank learning methods. *SIGIR '09*, 758–759. https://doi.org/10.1145/1571941.1572114
11. Nogueira, R. ve Cho, K. (2019). Passage Re-ranking with BERT. https://arxiv.org/abs/1901.04085
12. Chen, J., Xiao, S., Zhang, P., Luo, K., Lian, D. ve Liu, Z. (2024). M3-Embedding: Multi-Linguality, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation. *Findings of the ACL 2024*, 2318–2335. https://doi.org/10.18653/v1/2024.findings-acl.137
13. Ji, Z., Lee, N., Frieske, R. ve diğerleri (2023). Survey of Hallucination in Natural Language Generation. *ACM Computing Surveys*, 55(12), 1–38. https://doi.org/10.1145/3571730
14. Lewis, P., Perez, E., Piktus, A. ve diğerleri (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. *NeurIPS 2020*. https://arxiv.org/abs/2005.11401
15. Gao, T., Yen, H., Yu, J. ve Chen, D. (2023). Enabling Large Language Models to Generate Text with Citations. *EMNLP 2023*, 6465–6488. https://doi.org/10.18653/v1/2023.emnlp-main.398
16. Yang, A., Li, A., Yang, B. ve diğerleri (2025). Qwen3 Technical Report. https://arxiv.org/abs/2505.09388
17. Zobel, J. (1998). How reliable are the results of large-scale information retrieval experiments? *SIGIR '98*, 307–314. https://doi.org/10.1145/290941.291014
18. Thomas, P., Spielman, S., Craswell, N. ve Mitra, B. (2024). Large Language Models can Accurately Predict Searcher Preferences. *SIGIR '24*, 1930–1940. https://doi.org/10.1145/3626772.3657707
19. Järvelin, K. ve Kekäläinen, J. (2002). Cumulated gain-based evaluation of IR techniques. *ACM Transactions on Information Systems*, 20(4), 422–446. https://doi.org/10.1145/582415.582418
20. Wilcoxon, F. (1945). Individual Comparisons by Ranking Methods. *Biometrics Bulletin*, 1(6), 80–83. https://doi.org/10.2307/3001968
21. Holm, S. (1979). A Simple Sequentially Rejective Multiple Test Procedure. *Scandinavian Journal of Statistics*, 6(2), 65–70. https://www.jstor.org/stable/4615733
22. Voorhees, E. M. (2000). Variations in relevance judgments and the measurement of retrieval effectiveness. *Information Processing & Management*, 36(5), 697–716. https://doi.org/10.1016/S0306-4573(00)00010-8
23. Cohen, J. (1960). A Coefficient of Agreement for Nominal Scales. *Educational and Psychological Measurement*, 20(1), 37–46. https://doi.org/10.1177/001316446002000104
24. Cohen, J. (1968). Weighted kappa: Nominal scale agreement provision for scaled disagreement or partial credit. *Psychological Bulletin*, 70(4), 213–220. https://doi.org/10.1037/h0026256
25. Efron, B. (1979). Bootstrap Methods: Another Look at the Jackknife. *The Annals of Statistics*, 7(1), 1–26. https://doi.org/10.1214/aos/1176344552
26. Wilson, E. B. (1927). Probable Inference, the Law of Succession, and Statistical Inference. *Journal of the American Statistical Association*, 22(158), 209–212. https://doi.org/10.1080/01621459.1927.10502953
27. Landis, J. R. ve Koch, G. G. (1977). The Measurement of Observer Agreement for Categorical Data. *Biometrics*, 33(1), 159–174. https://doi.org/10.2307/2529310
28. Bonifacio, L., Jeronymo, V., Abonizio, H. Q. ve diğerleri (2021). mMARCO: A Multilingual Version of the MS MARCO Passage Ranking Dataset. https://arxiv.org/abs/2108.13897
29. Brown, L. D., Cai, T. T. ve DasGupta, A. (2001). Interval Estimation for a Binomial Proportion. *Statistical Science*, 16(2), 101–133. https://doi.org/10.1214/ss/1009213286
