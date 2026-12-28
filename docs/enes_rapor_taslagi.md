# TenderAI raporu: veri seti ve BM25 bölümleri (taslak)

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

## Kaynaklar

1. İzmir Büyükşehir Belediyesi. *Sonuçlanan İhale Bilgileri* (CC BY 4.0). Erişim: 27 Aralık 2026. https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri
2. Kapusuz Çilden, E. *Turkish stemming algorithm*. Snowball. https://snowballstem.org/algorithms/turkish/stemmer.html
3. Can, F., Koçberber, S., Balçık, E., Kaynak, C., Öcalan, H. Ç. ve Vursavaş, O. M. (2008). Information retrieval on Turkish texts. *Journal of the American Society for Information Science and Technology*, 59(3), 407–421. https://doi.org/10.1002/asi.20750
4. Robertson, S. ve Zaragoza, H. (2009). The Probabilistic Relevance Framework: BM25 and Beyond. *Foundations and Trends in Information Retrieval*. https://doi.org/10.1561/1500000019
5. Lù, X. H. (2024). BM25S: Orders of magnitude faster lexical search via eager sparse scoring. https://arxiv.org/abs/2407.03618
