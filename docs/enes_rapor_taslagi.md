# TenderAI raporu: veri seti, BM25 ve test seti bölümleri (taslak)

> Durum: Deney sonuçları henüz yok, ilgili yerler köşeli parantezle işaretli. Metin yapay zekâ desteğiyle hazırlandı; nihai rapora girmeden önce Enes tarafından gözden geçirilecek. Sayılar 27 Aralık 2026'da indirilen nihai veriden hesaplandı.

## 1. Veri seti

### 1.1 Kaynak ve lisans

Çalışmada İzmir Büyükşehir Belediyesi'nin açık veri portalında yayımladığı "Sonuçlanan İhale Bilgileri" veri seti kullanıldı [1]. Veri, CC BY 4.0 ile uyumlu İzmir Büyükşehir Belediyesi Açık Veri Lisansı kapsamında, kaynak gösterilerek kullanılabilir. Projenin başında ulusal ilan portalı ilan.gov.tr de değerlendirildi. Portalın kullanım koşulları içeriğin otomatik kopyalanmasına izin vermediği için bu kaynaktan veri kullanılmadı.

### 1.2 Toplama ve temizleme

Kayıtlar, belediyenin herkese açık servisinden sayfa sayfa indirildi. Servisin bildirdiği toplam kayıt sayısı sayfa sayısını hesaplamaya uygun değildir, çünkü servis kayıtların çoğunu iki kez gönderir. Bu nedenle indirme, art arda dört sayfada hiç ihale gelmeyene kadar sürecek biçimde tasarlandı; arada eksik veya boş bir sayfa görülürse işlem hatayla durur. Projede gerekmeyen IP adresi ve kullanıcı numarası alanları kaydedilmedi.

| Adım | Kayıt |
|---|---:|
| İndirilen satır (220 sayfa) | 4.605 |
| Her sayfada yinelenen, `IhaleId` değeri 0 olan kayıt | −220 |
| Aynı ihalenin yinelenen kopyaları | −2.123 |
| **Tekil ihale** | **2.262** |

Aynı ihalenin birden fazla kopyası varsa en güncel olanı seçildi. Silinmiş, pasif veya başlıksız ihaleler de elenecekti, ancak veride böyle bir kayıt çıkmadı. Biçimi bozuk 7 ihale kayıt numarası boş bırakıldı.

Kaynak zamanla güncellendiği için veri bu haliyle donduruldu. Dosyaların SHA-256 özetleri depoda saklanır ve deney kodu, veri değişmişse çalışmaz. Böylece bütün yöntemler aynı veri üzerinde karşılaştırılır.

### 1.3 Belgelerin yapısı

Her ihale bir belgedir. Aranan metin; başlık, belediye birimi, il, ihale türü, usul ve ihaleyi açan birimden oluşturuldu:

> 17 ADET OKULDA BAKIM ONARIM YAPILMASI. İzmir Büyükşehir Belediyesi Üst Yapı Yapım İhaleleri Şube Müdürlüğü. İZMİR. 17 ADET OKULDA BAKIM ONARIM YAPILMASI. Tür: YAPIM İHALESİ. Usul: Açık. Birim: Üst Yapı Yapım İhaleleri Şube Müdürlüğü. İhaleyi açan: …

Başlık metinde iki kez geçer: bir kez parçanın üst bilgisinde, bir kez ihale metninde. Bu, başlıktaki kelimelerin BM25'teki ağırlığını bir miktar artırır. İhale tarihi ve kayıt numarası yalnızca sonuç ekranında gösterilir, arama metninde yer almaz.

200 kelimeyi aşan metinler için 50 kelime örtüşen parçalara bölme desteği geliştirildi. En uzun belge 110 kelime olduğundan bu veride her ihale tek parçadır.

### 1.4 Özellikler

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

### 1.5 Sınırlılıklar

- **Kapsam:** Servis, indirme sırasında toplam 2.432 ihale bildirdi ancak 2.262 tanesini (%93) listeledi. Listelenmeyen ihaleler veride yoktur.
- **Tek kurum:** Veri yalnızca İzmir Büyükşehir Belediyesi'ni kapsar. Sonuçlar başka kurumlara veya uzun ihale ilanlarına doğrudan genellenemez.
- **Yinelenen ihaleler:** Kaynak, 6 ihaleyi içeriği aynı iki farklı numarayla kaydetmiştir. Dondurulmuş veri değiştirilmedi.
- **Kısa metin:** Şartname ve ilan metni bulunmaz. Sistem yalnızca yukarıdaki alanlarda geçen bilgilerle arama yapabilir.

## 2. Kelime eşleşmesine dayalı arama: Türkçe ön işleme ve BM25

### 2.1 Ön işleme

Sorgular ve belgeler aynı adımlardan geçer:

1. **Türkçe küçük harfe çevirme.** Önce "I" harfi "ı"ya, "İ" harfi "i"ye dönüştürülür. Python'un standart küçük harf işlevi "I"yı "i" yaptığı için "ALIMI" kelimesi "alimi" olur ve "alımı" ile eşleşmezdi. Başlıkların çoğu büyük harfle yazıldığından bu adım önemlidir.
2. **Kelimelere ayırma.** Noktalama atılır, sayılar korunur.
3. **Durak kelimeler.** "için", "ve", "ile" gibi tek başına ayırt edici olmayan kelimeler ve tek harfler çıkarılır.
4. **Gövdeleme.** Türkçede bir kelime çok sayıda ek alabildiği için üç seçenek hazırlandı ve deneyde karşılaştırılacak.

| Seçenek | Yöntem | "okullarda bakım-onarım hizmeti alımı" | Farklı terim |
|---|---|---|---:|
| `none` | Gövdeleme yok | okullarda, bakım, onarım, hizmeti, alımı | 2.861 |
| `snowball` | Türkçe Snowball gövdeleyicisi [2] | okul, bak, onar, hizmet, al | 2.377 |
| `prefix5` | Kelimenin ilk 5 harfi | okull, bakım, onarı, hizme, alımı | 2.131 |

İlk 5 harfi alma yönteminin seçilme nedeni, Can ve arkadaşlarının [3] Türkçe bilgi erişiminde basit kelime kısaltmanın gelişmiş gövdeleyicilere yakın başarı gösterdiğini bildirmesidir.

İki yöntem de hata yapar. Snowball "okul", "okulda" ve "okulları" kelimelerini aynı gövdede birleştirir, "ilacı" kelimesini de "ilaç" yapar. Buna karşılık "telefon" ve "telefonu" kelimelerini "telefo", "telefonlar" kelimesini "telefon" yaparak birbirinden ayırır. `prefix5` bu üç kelimeyi "telef" altında birleştirir, ancak "okul" ile "okullarda" kelimelerini ("okul" ve "okull") ayırır. Hangi hatanın sonucu daha çok etkilediği deneyle ölçülecektir.

### 2.2 BM25

BM25, bir belgeyi sorgudaki kelimeleri ne kadar içerdiğine göre puanlar [4]. Az sayıda belgede geçen kelimeler daha değerlidir; bir kelimenin tekrarı giderek azalan katkı sağlar ve uzun belgeler dengelenir. Çalışmada BM25S kütüphanesinin [5] Lucene sürümü kullanıldı:

$$
\text{BM25}(q,d)=\sum_{t\in q}\ln\!\left(1+\frac{N-n_t+0{,}5}{n_t+0{,}5}\right)\cdot\frac{f_{t,d}}{f_{t,d}+k_1\left(1-b+b\,\frac{|d|}{L}\right)}
$$

Burada *N* belge sayısı, *n_t* terimin geçtiği belge sayısı, *f_{t,d}* terimin belgedeki sıklığı, *|d|* belgenin uzunluğu, *L* ise ortalama belge uzunluğudur. Yaygın kullanılan *k₁* = 1,2 ve *b* = 0,75 değerleri seçildi. Test sorgularına göre ayarlama yapılmadı, çünkü bu sonuçları olduğundan iyi gösterebilirdi.

Bu formül verideki kalıp ifadeleri kendiliğinden etkisizleştirir. "İzmir", "büyükşehir", "tür" ve "usul" kelimeleri bütün belgelerde geçtiği için puana katkıları neredeyse sıfırdır. Sıralamayı "larvasit" veya "tabut" gibi ayırt edici kelimeler belirler.

### 2.3 Sisteme entegrasyon

BM25 modülü ham sorguyu alır, puanı sıfırdan büyük parçaları sıralı döndürür. Hiçbir kelime eşleşmezse sonuç boştur. Çıktı tek başına kullanılabildiği gibi, sıra birleştirme (RRF) ile anlamsal aramayla da birleştirilir.

İndeks parçaları sıra numarasıyla tuttuğundan, veri değişip indeks yenilenmezse sistem hata vermeden yanlış ihaleyi döndürebilirdi. Bunu önlemek için indeksle birlikte verinin özeti saklanır; yüklenen veri farklıysa indeks açılmaz.

### 2.4 Sınırlılıklar

- Yöntem eş anlamlıları bilmez: "mazot" araması "motorin" ihalesini bu kelimeyle bulamaz. Anlamsal arama ve hibrit yöntem bu eksik için eklendi.
- Yazım hataları düzeltilmez.
- Kesme işaretinden sonraki ekler ayrı kelime olur ("Belediye'nin" → "belediye", "nin").

### 2.5 Gövdeleme deneyi

Üç seçenek aynı 60 sorgu ve aynı ilgililik puanlarıyla, hem tek başına BM25'te hem hibrit aramada karşılaştırılacak.

| Gövdeleme | BM25 NDCG@10 | BM25 MRR | Hibrit NDCG@10 | Hibrit MRR |
|---|---|---|---|---|
| `none` | [deney] | [deney] | [deney] | [deney] |
| `snowball` | [deney] | [deney] | [deney] | [deney] |
| `prefix5` | [deney] | [deney] | [deney] | [deney] |

[Deney sonrası: farkların sorgu türlerine göre yorumu ve başarısız örnekler.]

## 3. Test seti

Arama yöntemlerini karşılaştırmak için sorgulardan ve bu sorgulara verilen ilgililik puanlarından oluşan bir test seti hazırlandı. [Etiketleme tamamlanınca bu bölümdeki plan cümleleri geçmiş zamana çevrilecek.]

### 3.1 Sorgular

Test seti 60 sorgudan oluşur. Üç grup üyesinin her biri 20 sorgu hazırlar.

| Tür | Ölçtüğü beceri | Örnek | Adet |
|---|---|---|---:|
| Kelime eşleşmeli | Belgede geçen kelimeyi bulma | "yangın hortumu" | 20 |
| Anlamsal, eş anlamlı | En az bir anahtar kelimenin eş anlamlısını tanıma | "mazot ve benzin alımı" → motorin ihalesi | 10 |
| Anlamsal, ortak kelimesiz | Hiç ortak kelime olmadan anlamı yakalama | "seyyar kitaplık otobüsü" → gezici kütüphane ihalesi | 10 |
| Koşullu | Konuyla birlikte yer, birim veya usul koşulunu karşılama | "Buca ilçesinde park yenileme işi" | 20 |

Anlamsal sorgular belirli bir hedef ihale düşünülerek yazılır. Ortak kelimesiz sorgularda koşul gözle değil kodla denetlenir: durak kelimeler çıkarılıp gövdeleme yapıldıktan sonra sorgu ile hedef ihale arasında, `snowball` ve `prefix5` seçeneklerinin ikisinde de ortak terim kalmamalıdır. Hedef ihale otomatik olarak ilgili sayılmaz, diğerleri gibi puanlanır.

Sorgular yazılırken arama sonuçlarına bakılmaması kararlaştırıldı. Aksi halde bir yöntemin zaten bulduğu ihalelere uygun sorgular seçilebilir ve karşılaştırma o yöntemi kayırırdı. q01–q20 sorgularını bir yapay zekâ aracı veriyi inceleyerek önerdi, Enes seçip onayladı. [q21–q60 sorgularının nasıl hazırlandığı: Hikmet ve Efe.]

### 3.2 Havuzlama

60 sorgunun 2.262 ihaleyle bütün eşleşmelerini, yani yaklaşık 136 bin çifti puanlamak mümkün değildir. Bu nedenle bilgi erişiminde yaygın olan havuzlama yöntemi kullanılır [6]: yalnızca arama yöntemlerinin üst sıralarda getirdiği ihaleler puanlanır.

Havuz 18 arama ayarının sonuçlarından kurulur. Dört ana yöntemden ve iki ek gövdeleme seçeneğinin BM25 aramalarından ilk 20, deneylerde denenecek diğer ayarlardan (RRF sabiti, yeniden sıralama derinliği ve modeli, gövdelemeli hibrit arama) ilk 10 ihale alınır. Yalnızca ana yöntemler havuzlansaydı, sonradan denenen bir ayarın bulduğu yeni ihaleler puansız kalır ve haksız yere ilgisiz sayılırdı.

Havuzdaki ihaleler numaralarına göre sıralanır; hangi yöntemin hangi sırada bulduğu puanlayana gösterilmez. Havuz kurulduktan sonra sorgular veya veri değişirse kod eski havuzu kabul etmez. Havuz dosyası arama ayarlarını, model sürümlerini ve indeks özetlerini de saklar. Deneylerden sonra ayrı bir denetim, sonuçların aynı girdilerle üretildiğini ve ölçülen ilk sonuçlarda puansız ihale kalmadığını kontrol eder. [Denetimin sonucu.]

[Nihai havuz: toplam çift sayısı ve sorgu başına ortalama.]

### 3.3 İlgililik puanları

| Puan | Anlamı |
|---:|---|
| 2 | Çok ilgili: aranan iş, ürün veya hizmet bu ve varsa koşula da uyuyor |
| 1 | Kısmen ilgili: konuyla bağlantılı, ama başka bir iş veya bir koşula uymuyor |
| 0 | İlgisiz: konusu farklı veya yalnızca "alım", "bakım" gibi genel bir kelime ortak |

Havuzdaki bütün çiftleri yerelde çalışan `gemma3:12b` dil modeli puanlar. Dil modellerinin ilgililik puanlamasında insanlara yakın sonuç verebildiği bildirilmiştir [7], ancak bu her veri ve model için geçerli sayılamaz; bu yüzden puanlar ayrıca insan değerlendirmesiyle denetlenir. Soru-cevap bölümünde kullanılan `qwen3:8b` modeli puanlamada kullanılmaz, böylece aynı model hem cevap üreten hem değerlendiren konumda olmaz.

Modele yönerge, sorgu ve ihalenin başlığı, birimi, türü, usulü ve tarihi verilir. Model kısa bir gerekçe ve puan döndürür. Yönerge, test setine alınmayan birkaç deneme sorgusuyla düzenlendi. İlk halinde model, "okulların tamiratı" aramasında yalnızca "tamir" kelimesi ortak olan araç bakım ihalelerine de 1 veriyordu. Yönergeye örnekler eklenince bu eğilim azaldı ama tamamen kaybolmadı. Bu nedenle kesinlik, duyarlılık ve MRR iki ayrı eşikle verilecek: 1 ve 2 puanı ilgili sayan geniş eşik ile yalnızca 2 puanı ilgili sayan dar eşik. İkisi arasındaki fark, 1 puanındaki olası cömertliğin sonuçları ne kadar etkilediğini gösterir. NDCG puanların derecesini doğrudan kullandığı için eşikten etkilenmez.

### 3.4 İnsan değerlendirmesiyle denetim

Üç grup üyesi aynı 99 çifti birbirinden bağımsız puanlar. Çiftler, modelin 0, 1 ve 2 verdiği çiftlerden 33'er tane olacak biçimde rastgele seçilir; bir puandan yeterli çift yoksa kalanı diğerlerinden tamamlanır. Puanlama dosyasında modelin puanı yer almaz ve her üye çiftleri farklı sırada görür.

Uyum Cohen'in kappa katsayısıyla [8] ölçülür. Kappa, şansla beklenen uyumu hesaptan çıkarır: 1 tam uyumu, 0 şans düzeyini gösterir. Puanlar sıralı olduğu için karesel ağırlıklı kappa [9] da verilir; bu ölçü 0 ile 2 arasındaki ayrılığı, 0 ile 1 arasındakinden dört kat ağır sayar. Model, üç kişinin puanlarının ortancasıyla karşılaştırılır. Üyelerin kendi aralarındaki uyumu da raporlanır, çünkü insanların anlaşamadığı yerde modelden tam uyum beklenemez.

| Karşılaştırma | Aynı puan | Kappa | Ağırlıklı kappa (%95 güven aralığı) |
|---|---|---|---|
| Model – ortak insan puanı | [sonuç] | [sonuç] | [sonuç] |
| Enes – Hikmet | [sonuç] | [sonuç] | [sonuç] |
| Enes – Efe | [sonuç] | [sonuç] | [sonuç] |
| Hikmet – Efe | [sonuç] | [sonuç] | [sonuç] |

### 3.5 Sınırlılıklar

- **Havuz dışı ihaleler:** Hiçbir yöntemin üst sıralarda bulamadığı ilgili ihaleler bilinmez. Bu yüzden duyarlılık (recall), gerçek değil bilinen ilgili ihalelere göre hesaplanır.
- **Dengeli örneklem:** 99 çift puanlara göre dengeli seçildiği için buradaki uyum, bütün havuzdaki uyumun doğrudan tahmini değildir.
- **Sorguların kaynağı:** Sorguları gerçek kullanıcılar değil, veriyi bilen grup üyeleri ve bir yapay zekâ aracı hazırladı. Gerçek aramaların dağılımını yansıtmayabilir.
- **Değerlendirenler:** Puanlayan üç kişi sistemi geliştiren kişilerdir ve ihale uzmanı değildir.
- **Küçük alt gruplar:** Eş anlamlı ve ortak kelimesiz gruplarda 10'ar sorgu vardır. Aralarındaki farklar kesin sonuç gibi yorumlanmamalıdır.

## Kaynaklar

1. İzmir Büyükşehir Belediyesi. *Sonuçlanan İhale Bilgileri* (CC BY 4.0). Erişim: 27 Aralık 2026. https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri
2. Kapusuz Çilden, E. *Turkish stemming algorithm*. Snowball. https://snowballstem.org/algorithms/turkish/stemmer.html
3. Can, F., Koçberber, S., Balçık, E., Kaynak, C., Öcalan, H. Ç. ve Vursavaş, O. M. (2008). Information retrieval on Turkish texts. *Journal of the American Society for Information Science and Technology*, 59(3), 407–421. https://doi.org/10.1002/asi.20750
4. Robertson, S. ve Zaragoza, H. (2009). The Probabilistic Relevance Framework: BM25 and Beyond. *Foundations and Trends in Information Retrieval*. https://doi.org/10.1561/1500000019
5. Lù, X. H. (2024). BM25S: Orders of magnitude faster lexical search via eager sparse scoring. https://arxiv.org/abs/2407.03618
6. Zobel, J. (1998). How reliable are the results of large-scale information retrieval experiments? *SIGIR '98*, 307–314. https://doi.org/10.1145/290941.291014
7. Thomas, P., Spielman, S., Craswell, N. ve Mitra, B. (2024). Large Language Models can Accurately Predict Searcher Preferences. *SIGIR '24*, 1930–1940. https://doi.org/10.1145/3626772.3657707
8. Cohen, J. (1960). A Coefficient of Agreement for Nominal Scales. *Educational and Psychological Measurement*, 20(1), 37–46. https://doi.org/10.1177/001316446002000104
9. Cohen, J. (1968). Weighted kappa: Nominal scale agreement provision for scaled disagreement or partial credit. *Psychological Bulletin*, 70(4), 213–220. https://doi.org/10.1037/h0026256
