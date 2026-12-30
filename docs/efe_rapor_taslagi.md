# TenderAI raporu: sistem mimarisi, soru-cevap (RAG), RAG deneyi ve insan-LLM uyumu bölümleri (taslak)

> Durum: İnsan-LLM uyumunun yöntemi yazıldı, sonuçları 99 çift puanlanınca eklenecek. Henüz belli olmayan yerler köşeli parantezle işaretli. Metin yapay zekâ desteğiyle hazırlandı; nihai rapora girmeden önce Efe tarafından gözden geçirilecek. RAG deneyinin cevapları ve puanları `docs/results/rag_answers.json` dosyasındadır.

## 1. Sistem mimarisi

### 1.1 Genel bakış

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

### 1.2 Bileşenler

| Bileşen | Klasör | Görevi | Geliştiren |
|---|---|---|---|
| Veri hazırlama | `backend/ingest` | Açık veriyi indirir, temizler, ihale dosyalarını üretir | Enes |
| Kelime araması | `backend/retrieval` | Türkçe ön işleme ve BM25 | Enes |
| Anlamsal arama ve arama motoru | `backend/retrieval` | E5 ve FAISS, RRF, yeniden sıralama; dört yöntemi tek motorda toplar | Hikmet |
| Soru-cevap | `backend/rag` | Bulunan ihalelerden kaynak gösteren cevap üretir | Efe |
| API | `backend/api` | Arayüzden gelen istekleri karşılar | Efe |
| Arayüz | `frontend` | Arama ekranı (Enes), karşılaştırma ekranı (Hikmet), soru-cevap ekranı ve ekranların birleştirilmesi (Efe) | Üç üye |
| Değerlendirme | `backend/eval` | Etiketleme (Enes), metrikler ve deneyler (Hikmet), insan-LLM uyumu, grafikler ve RAG deneyi (Efe) | Üç üye |

Sunucu tarafı Python ile, arayüz React ve TypeScript ile yazıldı. Başlıca kütüphaneler BM25S, Sentence Transformers, FAISS ve FastAPI'dir. Dil modelini Ollama çalıştırır.

Arama motoru, API'den ve arayüzden bağımsız bir Python kütüphanesidir. API, etiketleme havuzu ve deneyler aynı `SearchEngine` sınıfını kullanır. Böylece deneylerde ölçülen sıralama ile kullanıcının ekranda gördüğü sıralama aynı koddan çıkar.

### 1.3 API

| Adres | Girdi | Cevap |
|---|---|---|
| `/api/search` | Sorgu, yöntem, sonuç sayısı (1–20) | Seçilen yöntemin sıraladığı ihaleler ve geçen süre |
| `/api/compare` | Sorgu, sonuç sayısı (1–20) | Dört yöntemin sonuçları, her ihalenin BM25 ve anlamsal aramadaki sırası |
| `/api/ask` | Soru, kaynak sayısı (1–5) | Önce bulunan ihaleler, sonra cevabın parçaları, en son cevapta geçen kaynak numaraları |

Boş sorgu veya bilinmeyen yöntem gibi geçersiz istekler hata koduyla geri çevrilir.

### 1.4 Tasarım kararları

- **Modeller bir kez yüklenir.** İndeksler ve arama modelleri her istekte değil, sunucu açılırken belleğe alınır.
- **Yanlış indeksle açılmaz.** Her indeks, kurulduğu verinin özetini saklar. Veri değişmiş ama indeks yenilenmemişse sunucu hata vererek durur; aksi halde sistem fark edilmeden yanlış ihaleyi gösterebilirdi.
- **İki arama paralel çalışır.** Hibrit aramada BM25 ve anlamsal arama aynı anda çalıştırılır. Bu veri boyutunda kazancı küçüktür: Bölüm 3'teki 20 soruda BM25 ortalama 1 ms, anlamsal arama 20 ms, yeniden sıralama ise 1,6 saniye sürdü. Daha büyük bir veride iki arama da uzayacağı için kazancın artması beklenir.
- **Cevap yazıldıkça gösterilir.** Dil modelinin cevabı bitirmesi saniyeler sürer. `/api/ask` bu yüzden cevabı tek parça değil, satır satır JSON olarak gönderir. Kullanıcı önce bulunan ihaleleri görür, cevap bunun üstüne yazılır.
- **Sorular dışarı gönderilmez.** Arama modelleri ve dil modeli bilgisayara bir kez indirilir, sonra yerelde çalışır. API anahtarı veya ücretli bir servis gerekmez.
- **Eski sonuç yenisine karışmaz.** Yeni bir istek başlayınca süren istek iptal edilir. Arama ve karşılaştırma ekranları, eksik ya da başka bir sorguya ait cevabı göstermek yerine hata verir.
- **Model çıktısı düz metindir.** Cevap ekrana HTML olarak değil metin olarak yazılır. Kaynak bağlantıları yalnızca `http` veya `https` ile başlıyorsa tıklanabilir.

### 1.5 Sınırlılıklar

- Sistem yerelde ve tek kullanıcı için tasarlandı. Kullanıcı girişi, arama geçmişi ve çok kullanıcılı yük denemesi yoktur.
- Arama modelleri aynı anda tek istek işler, birlikte gelen istekler sıra bekler.
- Yeni ihaleler kendiliğinden eklenmez. Veri değişirse iki indeks elle yeniden kurulur.

## 2. Kaynak gösteren soru-cevap (RAG)

### 2.1 Yaklaşım

Dil modelleri akıcı ama yanlış bilgi üretebilir [1]. İhale tarihi veya kayıt numarası gibi bilgilerde bu kabul edilemez. Bu nedenle erişimle desteklenen üretim (retrieval-augmented generation, RAG) [2] kullanıldı: önce soruyla ilgili ihaleler aranır, sonra dil modelinden yalnızca bu ihalelere dayanan bir cevap istenir. Özgün çalışmada soru kodlayıcısı ile üretici model birlikte eğitilir. Burada hazır modeller eğitilmeden kullanıldı; dil modeli ihalelere yalnızca kendisine verilen metin üzerinden ulaşır.

Cevaptaki her bilginin yanına kaynağının numarası yazdırılır. Kaynak göstermek, cevabın doğrulanabilmesini kolaylaştıran bir yöntemdir [3]. Hazır bir RAG kütüphanesi kullanılmadı, bütün adımlar `backend/rag/generator.py` ve `backend/api/main.py` dosyalarındadır.

### 2.2 Kaynakların seçilmesi

Soru, arama motoruna olduğu gibi verilir ve hibrit arama + yeniden sıralama (`hybrid_rerank`) ile ilk 5 ihale alınır. Dil modeli yalnızca bu 5 ihaleyi gördüğü için üst sıraların doğruluğu burada diğer ekranlardan daha önemlidir. [Ana deneyin sonucu bu yöntem seçimini destekliyor mu: Hikmet'in tablosuna göre yazılacak.]

Kaynak sayısını modelin bir seferde okuyabildiği metin belirledi. Ollama, modeli bu bilgisayarda varsayılan olarak 4.096 tokenlık bağlamla çalıştırır. Verideki en uzun 5 ihale, yönerge ve soruyla birlikte 2.798 token tutar ve sığar. En uzun 10 ihale 4.994 token tutar ve sığmaz; bu durumda Ollama hata vermeden metnin bir kısmını atar. Kaynaklar fark edilmeden kaybolmasın diye üst sınır 5 olarak belirlendi.

Her ihale modele numarasıyla birlikte verilir: başlık, kurum, ihale tarihi, ihale kayıt numarası ve arama metni. Tarih ve kayıt numarası arama metninde bulunmadığı için ayrıca eklenir.

### 2.3 Modele verilen yönerge

| Kural | Nedeni |
|---|---|
| Yalnızca verilen kaynakları kullan, tahmin yürütme | Uydurma bilgiyi önlemek |
| Her bilginin sonuna kaynağının numarasını yaz | Cevabın kontrol edilebilmesi |
| Soruyla ilgisi olmayan kaynaklardan söz etme | Bulunan 5 ihalenin bir kısmı ilgisiz olabilir |
| Cevap kaynaklarda yoksa yalnızca "Bu bilgi bulunan ihalelerde yer almıyor." yaz | Modelin bilmediğini açıkça söylemesi |
| Kısa ve Türkçe cevap ver | Okunabilirlik ve süre |
| Soruya uyan ihale birden fazlaysa hepsini, tarihi ve kaynağıyla yaz | Aşağıdaki deneme |

Son kural geliştirme sırasında eklendi. "Yangın hortumu ihalesinin kayıt numarası nedir?" sorusuna üç ihale uyduğu halde sistem yalnızca birini yazıyordu. Yeni kural 18 geliştirme sorusunda denendi. Birden fazla ihale uyan 10 soruda hepsini yazan cevap sayısı 1'den 8'e çıktı; tek ihale uyan 5 soruda ve cevabı olmayan 3 soruda sonuç bozulmadı. Bu sorular Bölüm 3'teki deneyde kullanılmadı.

### 2.4 Cevabın üretilmesi

Cevabı `qwen3:8b` modeli üretir. Qwen3 açık ağırlıklı bir model ailesidir ve 119 dil ve lehçeyi destekler [4]. 8 milyar parametreli bu sürümü, 16 GB bellekli bir bilgisayarda arama modelleriyle birlikte çalışabilir. Etiketlemede farklı bir model kullanılır, böylece aynı model hem cevap üreten hem puan veren konumda olmaz.

Kelime seçimindeki rastgeleliği azaltmak için sıcaklık 0,1 verildi. Qwen3'ün cevaptan önce uzun bir düşünme metni üretme özelliği kapatıldı, çünkü bekleme süresini uzatır. Ollama kapalıysa veya model indirilmemişse ekranda ne yapılması gerektiği yazar.

### 2.5 Kaynakların gösterilmesi

Cevaptaki `[1]` veya `[2, 3]` biçimindeki numaralar kodla ayıklanır. Listede olmayan bir numara, örneğin 5 kaynak varken `[7]`, kaynak sayılmaz. Ekranda her numara bir düğmedir; tıklanınca o ihalenin kartı açılır, karttan belediyenin kaynak sayfasına gidilir. Kullanıcı bulunan 5 ihalenin hepsini görür, cevapta kullanılanlar ayrıca işaretlenir.

[Şekil: soru-cevap ekranının görüntüsü.]

### 2.6 Sınırlılıklar

- **Yalnızca ilk 5 ihale:** Soruya 5'ten fazla ihale uyuyorsa hepsi yazılamaz. "Kaç ihale yapıldı?" gibi sayma sorularının cevabına bu yüzden güvenilmemelidir.
- **Aramaya bağımlılık:** Doğru ihale ilk 5'e giremezse model doğru cevap veremez.
- **Kaynak denetimi:** Kod, numaranın listede olduğunu denetler; bilginin o ihalede gerçekten yazdığını denetlemez. Ekranda bu yüzden cevabın kaynağından kontrol edilmesi istenir.
- **Veride olmayan bilgiler:** Kazanan firma ve sözleşme bedeli gibi bilgiler veri setinde yoktur.
- **Tek soru:** Her soru bağımsızdır, sistem önceki soruları hatırlamaz.

## 3. RAG deneyi

Deney iki soruyu cevaplar: Cevap doğru mu? Gösterilen kaynak o bilgiyi gerçekten içeriyor mu?

### 3.1 Sorular

| Tür | Ölçtüğü beceri | Örnek | Soru |
|---|---|---|---:|
| Tek ihale | Bir ihaledeki bilgiyi bulma | "Torf alımı ihalesini hangi birim açtı?" | 8 |
| Birden çok ihale | Uyan 2–4 ihalenin hepsini yazma | "Palmiye kırmızı böceği için hangi tarihlerde ihale yapıldı?" | 4 |
| Farklı kelimelerle | Soruda veridekinden farklı kelimeler kullanılsa da bulma | "Yangın tüpü dolumu…" → "yangın söndürme cihazları dolum hizmeti" | 4 |
| Cevabı veride yok | Bilgi uydurmama | "Işık robotu alımı ihalesini hangi firma kazandı?" | 4 |

Soruları bir yapay zekâ aracı önerdi, Efe doğru cevaplarıyla birlikte onayladı. 18 sorunun konusu veriden rastgele çekilen ihalelerden, 2 sorununki veride hiç geçmeyen işlerden seçildi. Yönerge geliştirilirken kullanılan sorular deneye alınmadı.

Sorular, doğru cevaplar ve puanlama kuralı, sistem bu sorularla çalıştırılmadan önce depoya kaydedildi (commit `19ab17e`). Böylece hiçbiri sistemin cevaplarına bakılarak değiştirilmedi.

### 3.2 Yöntem

Sorular, arayüzün kullandığı `/api/ask` adresine birer kez soruldu. Ayarlar Bölüm 2'deki gibidir: `hybrid_rerank`, 5 kaynak, `qwen3:8b`, 2.262 ihale. Modelin belleğe yüklenmesi ilk sorunun süresine eklenmesin diye önce, sonuçlara katılmayan bir ısınma sorusu soruldu. Modelin sürümü, yönerge ve veri özetleri cevaplarla birlikte kaydedildi. Deney `backend/eval/rag_experiment.py` ile yeniden çalıştırılabilir.

Cevapları Efe şu kurala göre elle puanladı:

| Ölçüt | Puan | Anlamı |
|---|---:|---|
| Doğruluk | 2 | Doğru cevaptaki bilgilerin hepsi var, yanlış bilgi yok |
| | 1 | Bir kısmı eksik veya yanında yanlış bilgi var |
| | 0 | Doğru bilgi hiç yok; cevabı veride olmayan soruda bilgi uydurulmuş |
| Kaynak | 1 | Cevaptaki her bilgi, yanında numarası yazan ihalede var |
| | 0 | Numara eksik veya yanlış |

Elle verilen puanların yanında iki değer kodla hesaplandı. *İhale bulundu*, doğru ihalelerin kaçının ilk 5 sonuçta olduğunu; *ihale gösterildi*, kaçının cevapta kaynak gösterildiğini sayar. Bu iki değer, bir hatanın aramadan mı yoksa cevap üretiminden mi geldiğini ayırmaya yarar.

Tam doğru cevap oranı, %95 Wilson güven aralığıyla [5] verildi:

$$
\frac{\hat p+\frac{z^2}{2n}\pm z\sqrt{\frac{\hat p(1-\hat p)}{n}+\frac{z^2}{4n^2}}}{1+\frac{z^2}{n}}
$$

Burada *p̂* tam doğru cevap oranı, *n* soru sayısı, *z* = 1,96'dır. Yaygın kullanılan basit (Wald) aralık az sayıda gözlemde güvenilir değildir; küçük örneklemlerde Wilson aralığı önerilir [6].

### 3.3 Sonuçlar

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

### 3.4 Hata analizi

Tek yanlış cevap "Başıboş köpeklerin toplanması için hangi tarihlerde ihale yapıldı?" sorusundadır. Doğru cevap üç tarihtir. Sistem üç ihaleden yalnızca birini ilk 5'te buldu ve tarih yerine o ihalenin adını yazdı. Üç ihalenin her aşamadaki sırası:

| İhale tarihi | BM25 | Anlamsal | Hibrit (RRF) | Hibrit + rerank |
|---|---:|---:|---:|---:|
| 01.09.2023 | 16 | 2 | 2 | 9 |
| 07.01.2025 | bulunamadı | 11 | 24 | 16 |
| 11.06.2026 | bulunamadı | 1 | 12 | 4 |

Soruda "başıboş köpeklerin toplanması", veride "sahipsiz hayvanların yakalama, nakil ve tedavi hizmeti" yazar. Anlamsal arama bu farkı aştı ve iki ihaleyi ilk iki sıraya koydu. BM25 en çok 200 aday döndürür, ancak puanı sıfır olan ihaleyi hiç listelemez. Bu soruda yalnızca 16 ihale buldu. İki doğru ihale, soruyla ortak kelimeleri olmadığı için bu listede yoktur; üçüncüsü yalnızca adındaki "sokak köpeği" sayesinde 16. ve son sıradadır.

RRF iki listede de geçen ihaleleri öne çıkarır. Yalnızca anlamsal aramada 1. olan ihale 1/61 ≈ 0,016 puan alır. BM25'te 8., anlamsal aramada 21. olan köpek maması alımı ise 1/68 + 1/81 ≈ 0,027 puanla öne geçer. Yeniden sıralama modeli de adında "köpek" geçen mama alımlarını üstte bıraktı ve ilk 5 sonucun dördü mama alımı oldu. Bu soruda yalnızca anlamsal arama kullanılsaydı üç ihaleden ikisi ilk 5'e girerdi; yani birleştirme her sorguda kazandırmaz. Yöntemlerin genel karşılaştırması 60 sorguluk ana deneyde yapılır.

İkinci hata üretimdedir. Bulunan ihalenin tarihi modele verilen metinde yazdığı halde model tarihi değil ihalenin adını yazdı.

Sistem bu sonuca göre değiştirilmedi. Aynı sorularla hem ayar yapıp hem ölçüm yapmak, sonucu olduğundan iyi gösterirdi.

Bu cevaba ilk puanlamada yanlışlıkla 2 verilmişti. Kodla hesaplanan "ihale bulundu" değeri (5/7) puanla uyuşmadığı için fark edildi ve kurala göre 0 olarak düzeltildi.

### 3.5 Süre

Bir soru ortalama 13,0 saniyede cevaplandı (en az 8,2, en çok 17,6 saniye; Apple M4, 16 GB bellek). Aynı bilgisayarda aynı 20 soru yalnızca arama motoruna sorulduğunda arama ortalama 1,6 saniye sürdü. Yani sürenin yaklaşık sekizde yedisi cevabın üretilmesinde geçer. Cevabın yazıldıkça gösterilmesi bu yüzden önemlidir: kullanıcı bulunan ihaleleri iki saniyeden kısa sürede görür.

### 3.6 Sınırlılıklar

- **Küçük örneklem:** 20 soruyla güven aralığı geniştir, gerçek başarı %76 kadar düşük de olabilir. Türlerde 4–8 soru olduğu için türler arasındaki farklar kesin sonuç gibi yorumlanmamalıdır.
- **Tek değerlendiren:** Cevapları sistemi geliştiren kişi, doğru cevabı görerek puanladı. İkinci bir kişi bağımsız puanlama yapmadı.
- **Soruların kaynağı:** Sorular gerçek kullanıcılardan gelmedi ve hepsi tarih, kayıt numarası, birim, usul gibi kısa bir bilgi istiyor. Yorum veya karşılaştırma isteyen sorular denenmedi.
- **Tek çalıştırma:** Her soru bir kez soruldu. Sıcaklık 0 olmadığı için cevaplar yeni bir çalıştırmada küçük farklar gösterebilir.
- **RAG'in katkısı ayrı ölçülmedi:** Aynı modelin kaynak verilmeden vereceği cevaplarla veya başka bir dil modeliyle karşılaştırma yapılmadı.

## 4. İnsan-LLM uyumu

Arama deneylerindeki bütün ölçümler, `gemma3:12b` modelinin verdiği ilgililik puanlarına dayanır. Bu puanlar insan kararlarından uzaksa yöntemlerin karşılaştırması da yanıltıcı olabilir. Bu bölüm, üç grup üyesinin elle puanladığı 99 çiftle modelin puanlarını denetler. Puanların anlamı, çiftlerin seçilmesi ve kör puanlamanın kuralları test seti bölümünde anlatıldı. [Puanlama bitince bu bölümdeki plan cümleleri geçmiş zamana çevrilecek.]

İnsanların her çifte aynı puanı vermesi de beklenmez. Voorhees [7], farklı kişilerin ilgililik kararları belirgin biçimde ayrılsa bile arama yöntemlerinin sıralamasının büyük ölçüde aynı kaldığını gösterdi. Ancak bu bulgu insan kararları içindir. Bir dil modeli hep aynı yönde hata yapıyorsa belirli bir yöntemi kayırabilir. Bu yüzden burada yalnızca uyumun büyüklüğüne değil, hataların yönüne de bakılır.

### 4.1 Hesaplama

**Ortak insan puanı.** LLM, üç üyenin puanlarının ortancasıyla karşılaştırılır. En az iki üye aynı puanı verdiyse ortanca o puandır, üçü de farklı puan verdiyse 1'dir.

**Ölçüler.** Aynı puan oranı, Cohen'in kappa katsayısı [8] ve karesel ağırlıklı kappa [9] hesaplanır. Ana ölçü ağırlıklı kappa'dır, çünkü puanlar sıralıdır: ilgisiz bir ihaleye 2 vermek, 1 vermekten daha büyük bir hatadır.

$$
\kappa_w = 1 - \frac{\sum_{i,j} (i-j)^2 O_{ij}}{\sum_{i,j} (i-j)^2 E_{ij}}
$$

Burada *O*, bir tarafın *i*, diğerinin *j* puanını verdiği çift sayısıdır. *E*, iki tarafın puanları birbirinden bağımsız olsaydı beklenen sayıdır. Sonuç 1 ise uyum tamdır, 0 ise şans düzeyindedir.

**Güven aralığı.** 99 çift, yerine koyarak 2.000 kez yeniden seçilir ve ağırlıklı kappa her seferinde baştan hesaplanır. Sonuçların ortadaki %95'i güven aralığını verir (bootstrap [10]).

Hesabı `backend/eval/agreement.py` yapar ve sonucu `docs/results/agreement.json` dosyasına yazar. Boş veya geçersiz bir puan varsa ya da üyelerin puanladığı çiftler aynı değilse kod sonuç üretmeden durur.

### 4.2 Sonuçların nasıl yorumlanacağı

Yorum sonuca göre seçilmesin diye aşağıdaki sorular ve ölçütler, puanlar belli olmadan yazıldı ve depoya kaydedildi (commit `46b08fe`).

| Soru | Bakılan değer | Yorum |
|---|---|---|
| LLM bir üye kadar tutarlı mı? | LLM'in üç üyeyle ağırlıklı kappa ortalaması | Üyelerin kendi aralarındaki en düşük değerden küçük değilse evet |
| 2 puanı güvenilir mi? | LLM'in 2 verdiği çiftlerde ortak insan puanının da 2 olma oranı | Yarının altındaysa deney sonuçları kesin değil, yalnızca eğilim olarak yorumlanır |
| 1 puanı fazla cömert mi? | LLM'in 1 verdiği çiftlerde ortak insan puanının 0 olma oranı | Yarıyı aşarsa yalnızca 2'yi ilgili sayan dar eşik esas alınır |
| 0 puanı ilgili ihaleleri kaçırıyor mu? | LLM'in 0 verdiği çiftlerde ortak insan puanının 1 veya 2 olma oranı | Oran havuzdaki 0 sayısıyla çarpılır, kaçırılan ilgili ihalelerin tahmini sayısı verilir |

Sınır olarak yarının seçilmesinin nedeni şudur: bu sınır geçilirse puan, doğru olduğundan daha çok yanılıyor demektir. Son üç oranın her biri yaklaşık 33 çifte dayandığı için Wilson güven aralığıyla [5] birlikte verilir.

İlk soruda LLM ortak insan puanıyla değil, üyelerle tek tek karşılaştırılır. Ortanca kişisel farkları azalttığı için LLM'in onunla uyumu genellikle daha yüksek çıkar. Bu değeri iki üye arasındaki uyumla karşılaştırmak LLM'i kayırırdı.

Çiftler LLM'in puanlarına göre dengeli seçildiği için örnekteki aynı puan oranı bütün havuzu göstermez. Havuz için bu oran her LLM puanında ayrı hesaplanır, sonra o puanın havuzdaki payıyla ağırlıklandırılarak toplanır.

Sözel karşılık için Landis ve Koch'un ölçeği [11] ağırlıksız kappa'ya uygulanır: 0,00–0,20 çok zayıf, 0,21–0,40 zayıf, 0,41–0,60 orta, 0,61–0,80 güçlü, 0,81–1,00 neredeyse tam uyumdur. Bu sınırlar yazarların kendi seçimidir, kesin kural değildir.

### 4.3 Sonuçlar

| Karşılaştırma | Aynı puan | Kappa | Ağırlıklı kappa | %95 güven aralığı |
|---|---:|---:|---:|---:|
| LLM – ortak insan puanı | [%__] | [__] | [__] | [__–__] |
| LLM – Efe | [%__] | [__] | [__] | [__–__] |
| LLM – Enes | [%__] | [__] | [__] | [__–__] |
| LLM – Hikmet | [%__] | [__] | [__] | [__–__] |
| Efe – Enes | [%__] | [__] | [__] | [__–__] |
| Efe – Hikmet | [%__] | [__] | [__] | [__–__] |
| Enes – Hikmet | [%__] | [__] | [__] | [__–__] |

Aşağıdaki tabloda her sütun, LLM'in o puanı verdiği çiftleri gösterir:

| Ortak insan puanı ↓ / LLM puanı → | 0 | 1 | 2 |
|---|---:|---:|---:|
| 0 | [__] | [__] | [__] |
| 1 | [__] | [__] | [__] |
| 2 | [__] | [__] | [__] |

[Dört sorunun cevabı ve havuz geneli için tahmin.]

### 4.4 Ayrılan puanlar

[LLM'in 1, ortak insan puanının 0 olduğu çiftler tek tek okunacak. Üç örnek verilecek: sorgu, ihale, puanlar ve LLM'in gerekçesi.]

Yönerge hazırlanırken LLM, yalnızca "tamir" gibi genel bir kelimesi ortak olan ihalelere de 1 verme eğilimi göstermişti (test seti bölümü). Bu eğilim sürüyorsa kelime eşleşmesine dayanan BM25, geniş eşikte olduğundan iyi görünebilir.

### 4.5 Sınırlılıklar

- **Az sayıda çift:** 99 çift havuzun küçük bir bölümüdür. LLM'in her puanı için yaklaşık 33 çift vardır, bu yüzden 4.2'deki oranların güven aralığı geniştir.
- **Bağımsızlık varsayımı:** Güven aralığı çiftleri birbirinden bağımsız sayar. Bazı çiftler aynı sorgudan geldiği için gerçek belirsizlik biraz daha büyük olabilir.
- **Dengeli seçimin bilinmesi:** Üyeler, çiftlerin LLM'in üç puanından eşit sayıda seçildiğini bilerek puanlar. Bu bilgi kararlarını farkında olmadan etkileyebilir.
- **Puanlar düzeltilmez:** İnsan puanları LLM'inkilerin yerine yazılmaz, bütün deneyler LLM puanlarıyla yapılır. Uyum düşük çıkarsa puanlar değil, sonuçların yorumu değişir.

## Kaynaklar

1. Ji, Z., Lee, N., Frieske, R. ve diğerleri (2023). Survey of Hallucination in Natural Language Generation. *ACM Computing Surveys*, 55(12), 1–38. https://doi.org/10.1145/3571730
2. Lewis, P., Perez, E., Piktus, A. ve diğerleri (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. *NeurIPS 2020*. https://arxiv.org/abs/2005.11401
3. Gao, T., Yen, H., Yu, J. ve Chen, D. (2023). Enabling Large Language Models to Generate Text with Citations. *EMNLP 2023*, 6465–6488. https://doi.org/10.18653/v1/2023.emnlp-main.398
4. Yang, A., Li, A., Yang, B. ve diğerleri (2025). Qwen3 Technical Report. https://arxiv.org/abs/2505.09388
5. Wilson, E. B. (1927). Probable Inference, the Law of Succession, and Statistical Inference. *Journal of the American Statistical Association*, 22(158), 209–212. https://doi.org/10.1080/01621459.1927.10502953
6. Brown, L. D., Cai, T. T. ve DasGupta, A. (2001). Interval Estimation for a Binomial Proportion. *Statistical Science*, 16(2), 101–133. https://doi.org/10.1214/ss/1009213286
7. Voorhees, E. M. (2000). Variations in relevance judgments and the measurement of retrieval effectiveness. *Information Processing & Management*, 36(5), 697–716. https://doi.org/10.1016/S0306-4573(00)00010-8
8. Cohen, J. (1960). A Coefficient of Agreement for Nominal Scales. *Educational and Psychological Measurement*, 20(1), 37–46. https://doi.org/10.1177/001316446002000104
9. Cohen, J. (1968). Weighted kappa: Nominal scale agreement provision for scaled disagreement or partial credit. *Psychological Bulletin*, 70(4), 213–220. https://doi.org/10.1037/h0026256
10. Efron, B. (1979). Bootstrap Methods: Another Look at the Jackknife. *The Annals of Statistics*, 7(1), 1–26. https://doi.org/10.1214/aos/1176344552
11. Landis, J. R. ve Koch, G. G. (1977). The Measurement of Observer Agreement for Categorical Data. *Biometrics*, 33(1), 159–174. https://doi.org/10.2307/2529310
