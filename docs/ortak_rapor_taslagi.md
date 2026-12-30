# TenderAI raporu: ortak bölümler (taslak)

> Durum: Giriş, geçerlilik sınırları ve gelecek çalışma yazıldı. Özet, tartışma ve sonuçtaki boş yerler deneylerden sonra doldurulacak; hepsi köşeli parantezle işaretli. Metin yapay zekâ desteğiyle hazırlandı; nihai rapora girmeden önce üç üye tarafından gözden geçirilecek.

## Rapor planı

Üç taslak aşağıdaki sırayla tek raporda birleştirilecek. Bu dosyadaki bölüm numaraları bu sıraya göredir. Birleştirme bitince bu bölüm silinecek.

| Bölüm | Kaynağı | Yazan | Eksik |
|---|---|---|---|
| Özet | Bu dosya | Ortak | Sonuçlar |
| 1. Giriş | Bu dosya | Ortak | Yok |
| 2. Veri seti | `enes_rapor_taslagi.md`, 1 | Enes | Yok |
| 3. Sistem mimarisi | `efe_rapor_taslagi.md`, 1 | Efe | Yok |
| 4.1 Türkçe ön işleme ve BM25 | `enes_rapor_taslagi.md`, 2.1–2.4 | Enes | Yok |
| 4.2 Anlamsal arama | `hikmet_report_draft.md` | Hikmet | Model sürümleri |
| 4.3 Hibrit arama ve yeniden sıralama | `hikmet_report_draft.md` | Hikmet | Yok |
| 5. Kaynak gösteren soru-cevap | `efe_rapor_taslagi.md`, 2 | Efe | Ekran görüntüsü, ana deneyle ilgili bir cümle |
| 6.1 Test seti | `enes_rapor_taslagi.md`, 3 | Enes | Havuzun büyüklüğü, denetim sonucu |
| 6.2 Ölçüler ve istatistik testi | `hikmet_report_draft.md` | Hikmet | Donanım bilgisi |
| 6.3 İnsan-LLM uyumu | `efe_rapor_taslagi.md`, 4 | Efe | Sonuçlar |
| 7.1 Dört yöntemin karşılaştırılması | `hikmet_report_draft.md` | Hikmet | Sonuçlar |
| 7.2 RRF sabiti, yeniden sıralama derinliği ve modeli | `hikmet_report_draft.md` | Hikmet | Sonuçlar |
| 7.3 Gövdeleme deneyi | `enes_rapor_taslagi.md`, 2.5 | Enes | Sonuçlar |
| 7.4 Soru-cevap deneyi | `efe_rapor_taslagi.md`, 3 | Efe | Yok |
| 8. Tartışma | Bu dosya | Ortak | Sonuçlar |
| 9. Sonuç | Bu dosya | Ortak | Sonuçlar |
| 10. Ekip ve katkılar | Bu dosya | Herkes kendi satırını | Enes ve Hikmet'in satırları |

Birleştirirken dikkat edilecekler:

- **Aynı adlar:** Her yerde "ihale" yazılır, "ilan" yazılmaz. Yöntemlerin adları BM25, Anlamsal, Hibrit (RRF) ve Hibrit + rerank olur.
- **Tekrar eden bölüm:** Kappa ve uyum tablosu iki taslakta da var. Çiftlerin seçilmesi ve kör puanlama 6.1'de, hesap ve sonuçlar 6.3'te kalır.
- **Kaynaklar:** Tek listede yeniden numaralanır. Cohen (1960) ve Cohen (1968) iki taslakta da geçiyor.
- **Göndermeler:** Taslaklardaki "Bölüm 2" gibi göndermeler yeni sıraya göre düzeltilir.
- **6.1'deki boş yer için Efe'nin cümlesi:** "q41–q60 için adayları bir yapay zekâ aracı, veriden rastgele çekilen ihalelere bakarak önerdi; Efe 20'sini onayladı."

## Özet

Bu çalışmada, İzmir Büyükşehir Belediyesi'nin 2.262 ihalesinde arama yapan ve ihalelerle ilgili soruları kaynak göstererek cevaplayan bir sistem geliştirildi. Sistem dört arama yöntemi sunar: kelime eşleşmesine dayanan BM25, E5 modeliyle anlamsal arama, ikisini RRF ile birleştiren hibrit arama ve hibrit sonucun cross-encoder ile yeniden sıralanması. [S1: yöntemlerin 60 sorgudaki NDCG@10 değerleri, en iyi yöntem ve farkın anlamlı olup olmadığı.] [S2: eş anlamlı ve ortak kelimesiz sorgulardaki sonuç.] [S3: yeniden sıralamanın katkısı ve eklediği süre.] Soru-cevap bölümünde dil modeli yalnızca bulunan ihalelere dayanır; 20 soruluk deneyde 19 soru tam doğru cevaplandı (%95 güven aralığı %76–%99). [S6: ilgililik puanlarını veren dil modelinin üç kişinin puanlarıyla uyumu.]

## 1. Giriş

### 1.1 Problem

Kamu kurumları birçok ürün, hizmet ve yapım işini ihaleyle satın alır. Bir ihaleyi arayan kişi, ihalenin başlığında hangi kelimenin kullanıldığını çoğu zaman bilmez. Kelime eşleşmesine dayanan arama ise yalnızca sorgudaki kelimeleri içeren belgeleri getirir. Bu çalışmada kullanılan 2.262 ihaleden dört örnek:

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

| No | Soru | Neye bakılır? | Bölüm |
|---|---|---|---|
| S1 | Hibrit arama, tek başına BM25'ten ve anlamsal aramadan daha iyi sıralıyor mu? | 60 sorguda NDCG@10 | 7.1 |
| S2 | Bu fark, eş anlamlı kelimeli ve hiç ortak kelimesi olmayan sorgularda nasıl değişiyor? | Bu iki gruptaki 10'ar sorguda NDCG@10 | 7.1 |
| S3 | Yeniden sıralama sonucu ne kadar iyileştiriyor, ne kadar süre ekliyor? | NDCG@10 ve sorgu süresi | 7.1, 7.2 |
| S4 | Gövdeleme yöntemi aramayı ne kadar etkiliyor? | BM25'te ve hibrit aramada NDCG@10 | 7.3 |
| S5 | Soru-cevap bölümü doğru cevap veriyor mu, gösterdiği kaynak o bilgiyi içeriyor mu? | 20 soruda elle puanlama | 7.4 |
| S6 | Deneylerin dayandığı LLM puanları insan kararlarıyla uyuşuyor mu? | 99 çiftte ağırlıklı kappa | 6.3 |

İlk üç soru projenin ana sorularıdır. S4 Türkçeye özgü bir tasarım kararını, S5 cevap üretimini, S6 ise ölçümlerin güvenilirliğini inceler.

## 8. Tartışma

### 8.1 Araştırma sorularının cevapları

Yorumlar sonuçlara göre seçilmesin diye aşağıdaki kurallar arama deneylerinden önce yazıldı. [Commit numarası.]

- **Fark ne zaman var sayılır:** Dört ana yöntem veya üç gövdeleme seçeneği arasında fark olduğu, yalnızca Holm düzeltmeli p değeri 0,05'in altındaysa söylenir. Farkın büyüklüğü de yazılır.
- **Fark gösterilemezse:** "Yöntemler eşit" denmez, "60 sorguyla fark gösterilemedi" denir.
- **Test yapılmayan yerler:** 10 sorguluk gruplarda ve RRF sabiti, derinlik, model denemelerinde istatistik testi yoktur. Buradaki ortalamalar yalnızca eğilim olarak yorumlanır.
- **İki eşik:** Kesinlik, duyarlılık ve MRR'de geniş ve dar eşik farklı yöntemleri öne çıkarırsa ikisi de yazılır. Hangisinin esas alınacağına 6.3'teki kurala göre karar verilir.

| Soru | Cevap |
|---|---|
| S1 | [NDCG@10 değerleri, farklar ve p değerleri] |
| S2 | [Eş anlamlı ve ortak kelimesiz gruplarda ortalamalar] |
| S3 | [NDCG@10 farkı, p değeri ve eklenen süre] |
| S4 | [Üç seçeneğin NDCG@10 değerleri ve p değerleri] |
| S5 | 20 sorunun 19'u tam doğru cevaplandı (%95 güven aralığı %76–%99). Kaynak gösteren 16 cevabın hepsinde numara, bilginin yazdığı ihaleyi gösteriyor. |
| S6 | [Ağırlıklı kappa ve 6.3'teki dört sorunun cevabı] |

### 8.2 Yöntemlerin zayıf kaldığı yerler

[Ana deneyden iki örnek: hibrit aramanın tek yöntemden kötü kaldığı bir sorgu ve hiçbir yöntemin iyi sonuç vermediği bir sorgu, nedenleriyle.]

Soru-cevap deneyindeki tek yanlış cevap, birleştirmenin her zaman kazandırmadığını gösterir (Bölüm 7.4). "Başıboş köpeklerin toplanması" sorusunda anlamsal arama, üç doğru ihaleden ikisini ilk iki sıraya koydu. Bunlardan birinci sıradaki ihalenin soruyla ortak kelimesi olmadığı için BM25 onu hiç bulamadı ve ihale birleştirmede 12. sıraya düştü. Yeniden sıralamadan sonra ilk beşte yalnızca bir doğru ihale kaldı.

### 8.3 Sonuçların geçerliliği

| Sınır | Sonucu nasıl etkileyebilir? | Alınan önlem |
|---|---|---|
| İlgililik puanlarını LLM verir | Model hep aynı yönde yanılırsa bir yöntemi olduğundan iyi gösterebilir | 99 çifti üç kişi modelin puanını görmeden puanlar; ikili ölçüler iki eşikle hesaplanır (6.1, 6.3) |
| Yalnızca havuzdaki ihaleler puanlanır | Hiçbir yöntemin bulamadığı ilgili ihaleler bilinmez, duyarlılık olduğundan yüksek çıkabilir | Havuz 18 arama ayarından kurulur; ölçülen sonuçlarda puansız ihale kalırsa kod sonuç yazmaz (6.1, 6.2) |
| 60 sorgu var, iki alt grupta 10'ar sorgu | Küçük farklar gösterilemeyebilir, alt gruplardaki farklar rastlantı olabilir | Yöntemler aynı sorgularda eşleştirilmiş testle karşılaştırılır; alt gruplar yalnızca eğilim olarak yorumlanır (6.2) |
| Sorguları ekip üyeleri ve yapay zekâ aracı hazırladı | Gerçek kullanıcıların aramalarını temsil etmeyebilir | Sorguların arama sonuçlarına bakılmadan yazılması kararlaştırıldı, sorgular puanlamadan önce donduruldu (6.1) |
| Farklı ayarlar da aynı 60 sorguda denenir | En iyi görünen ayar o sorgulara özgü olabilir | Ana karşılaştırma önceden belirlenen ayarlarla yapılır (RRF sabiti 60, derinlik 30); diğer denemeler keşif sayılır (7.2) |
| Soru-cevap deneyinde 20 soru ve tek değerlendiren var | Gerçek başarı %76 kadar düşük olabilir | Güven aralığı verildi; sorular, doğru cevaplar ve puanlama kuralı deneyden önce kaydedildi (7.4) |
| Veri tek belediyenin kısa kayıtlarıdır | Başka kurumlara ve uzun ihale metinlerine genellenemez | Sonuçlar bu kapsamla sınırlı yorumlanır (2) |

## 9. Sonuç

Bu çalışmada, 2.262 İzmir ihalesinde dört yöntemle arama yapan, yöntemleri yan yana gösteren ve soruları kaynak göstererek cevaplayan bir sistem kuruldu. [S1, S2 ve S3'ün cevabı iki üç cümleyle; hangi yöntemin hangi durumda önerildiği.] Soru-cevap bölümü 20 soruluk deneyde 19 soruyu tam doğru cevapladı ve bilgi veride yokken uydurma yapmadı. [S6: sonuçlara ne kadar güvenilebileceği.]

Çalışma şu yönlerde geliştirilebilir:

- **Veri:** Başka kurumların ihaleleri ve şartname metinleri eklenerek sonuçların orada da geçerli olup olmadığı görülebilir.
- **Sorgular:** Gerçek kullanıcı aramalarından daha büyük bir test seti kurulabilir.
- **Birleştirme:** RRF, iki yönteme her sorguda eşit ağırlık verir. Sorgudaki kelimeler veride az geçiyorsa anlamsal aramaya daha çok ağırlık vermek denenebilir.
- **Modeller:** E5 ve yeniden sıralama modeli Türkçe ihale metinleriyle eğitilebilir.
- **Soru-cevap:** Cevaptaki bilginin gösterilen ihalede gerçekten yazıp yazmadığı kodla denetlenebilir. "Kaç ihale yapıldı?" gibi soruların cevabı dil modeline yazdırılmak yerine doğrudan veriden sayılabilir.

## 10. Ekip ve katkılar

[Öğrenci numaraları herkese açık depoya yazılmadı, teslim edilecek rapora eklenecek.]

| Üye | Yaptığı işler |
|---|---|
| Enes Gülenç | [Enes yazacak] |
| Hikmet Özdemir | [Hikmet yazacak] |
| Efe Dizici | **Modül:** kaynak gösteren soru-cevap, API, arayüzün ortak iskeleti ve soru-cevap ekranı. **Değerlendirme:** insan-LLM uyumu ve sonuç grafikleri, RAG deneyinin yürütülmesi ve 20 cevabın elle puanlanması. **Test verisi:** q41–q60 sorguları ve 20 RAG sorusu, [99 çiftin puanlanması]. **Belgeler:** README'nin bir bölümü; raporun mimari, soru-cevap, RAG deneyi ve insan-LLM uyumu bölümleri, ortak bölümlerin ilk taslağı; sunumun soru-cevap, API ve arayüz bölümü. **İnceleme:** Hikmet'in dört, Enes'in iki PR'ının incelenip onaylanması (PR 2, 5, 13, 14, 23, 25). Önerileri üzerine arama ayarları ortak ayar dosyasına taşındı, arama ekranındaki yöntem adı karşılaştırma ekranıyla eşleştirildi ve q32 sorgusu düzeltildi. |

### Yapay zekâ kullanımı

Projede yapay zekâdan yardım alındı. Her üye kendi işinde nasıl yararlandığını yazar:

- **Enes:** [Enes yazacak]
- **Hikmet:** [Hikmet yazacak]
- **Efe:** Modüllerini geliştirirken ve rapor bölümlerini yazarken yapay zekâdan yardım aldı. Yapay zekâ kod ve metin taslaklarına, hata ayıklamaya, kontrollere ve PR incelemelerine katkıda bulundu; önerilerden hangilerinin kullanılacağına Efe karar verdi. Sistemi kendi bilgisayarında kurdu, testleri çalıştırdı, RAG deneyini yürüttü ve 20 cevabı elle puanladı. Test sorgularını ve RAG sorularını onayladı, ekip arkadaşlarının altı PR'ını inceledi ve kendi işini PR'larla ekip incelemesine sundu.

Bunun dışında iki dil modeli sistemin parçasıdır: `gemma3:12b` ilgililik puanlarını verir, `qwen3:8b` soruları cevaplar.

## Kaynaklar

1. Furnas, G. W., Landauer, T. K., Gomez, L. M. ve Dumais, S. T. (1987). The Vocabulary Problem in Human-System Communication. *Communications of the ACM*, 30(11), 964–971. https://doi.org/10.1145/32206.32212
2. Thakur, N., Reimers, N., Rücklé, A., Srivastava, A. ve Gurevych, I. (2021). BEIR: A Heterogenous Benchmark for Zero-shot Evaluation of Information Retrieval Models. *NeurIPS 2021 Datasets and Benchmarks Track*. https://arxiv.org/abs/2104.08663
