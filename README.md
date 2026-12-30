# TenderAI

Kamu ihalelerinde doğal dille arama yapan hibrit bilgi erişim sistemi. BM25 ve anlamsal aramayı RRF ile birleştirir,
sonuçları cross-encoder ile yeniden sıralar ve yerel bir dil modeliyle kaynak gösteren cevaplar üretir.

**Teknik rapor:** [docs/RAPOR.md](docs/RAPOR.md)

[![Kurulum testi](https://github.com/akilli-bilgi-erisim-proje/akilli-bilgi-proje/actions/workflows/kurulum.yml/badge.svg?branch=main)](https://github.com/akilli-bilgi-erisim-proje/akilli-bilgi-proje/actions/workflows/kurulum.yml) Aşağıdaki kurulum, temiz bir Windows ve Linux bilgisayarda otomatik denenir.

## Ekranlar

| Arama | Karşılaştırma | Soru-cevap |
|---|---|---|
| ![Arama ekranı](docs/gorseller/arama-ekrani.png) | ![Karşılaştırma ekranı](docs/gorseller/karsilastirma-ekrani.png) | ![Soru-cevap ekranı](docs/gorseller/soru-cevap-ekrani.png) |
| Seçilen yöntemle ihale arar | Aynı sorguyu dört yöntemle yan yana gösterir | Soruyu bulunan ihalelerden kaynak göstererek cevaplar |

## Sonuçlar

Dört yöntemin 60 sorgudaki ortalaması. Puanı 1 veya 2 olan ihaleler ilgili sayıldı, ölçümler ilk 10 sonuca bakar.

| Yöntem | NDCG@10 | Kesinlik | Duyarlılık | MRR | Ortanca süre (ms) |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,736 | 0,630 | 0,413 | 0,894 | 0,5 |
| Anlamsal | 0,678 | 0,592 | 0,378 | 0,875 | 53 |
| Hibrit (RRF) | 0,744 | 0,657 | 0,433 | 0,919 | 68 |
| Hibrit + rerank | 0,815 | 0,690 | 0,464 | 0,949 | 8.817 |

![Dört yöntemin NDCG@10 değeri ve sorgu süresi](docs/results/grafikler/yontemler.png)

En yüksek ortalama NDCG@10 değerini hibrit + rerank aldı (0,815); onu hibrit arama (0,744), BM25 (0,736) ve anlamsal arama (0,678) izledi. Yöntemler arasındaki farkların testi, sorgu türleri, ayar denemeleri ve soru-cevap deneyi raporun [7. bölümündedir](docs/RAPOR.md#7-deneyler-ve-bulgular).

## Ekip ve modüller

| Üye | Modüller |
|---|---|
| Enes Gülenç | `backend/ingest`, Türkçe ön işleme ve BM25 (`backend/retrieval`), etiketleme (`backend/eval`) |
| Hikmet Özdemir | FAISS, RRF, reranker, arama motoru (`backend/retrieval`), metrikler ve deneyler (`backend/eval`) |
| Efe Dizici | `backend/rag`, `backend/api`, `frontend`, insan-LLM uyumu ve grafikler (`backend/eval`) |

## Ön koşullar

- Windows, Linux veya Apple işlemcili Mac (PyTorch'un kullanılan sürümü Intel işlemcili Mac'e kurulmaz)
- Git
- [uv](https://docs.astral.sh/uv/) (Python 3.12'yi kendisi kurar) veya elle kurulmuş Python 3.12
- Arayüz için Node.js 24 veya üstü
- Soru-cevap için [Ollama](https://ollama.com)

Modeller toplam yaklaşık 8,5 GB yer tutar ve internetten bir kez indirilir. API anahtarı veya ortam değişkeni gerekmez,
varsayılan ayarlar `backend/config.py` dosyasındadır.

## Kurulum

1. Depoyu klonlayın:

   ```bash
   git clone https://github.com/akilli-bilgi-erisim-proje/akilli-bilgi-proje.git
   cd akilli-bilgi-proje
   ```

2. Python paketlerini kurun:

   ```bash
   uv sync
   ```

   uv kullanmıyorsanız Python 3.12 ile sanal ortam kurun. Bu durumda sonraki komutların başındaki `uv run` yazılmaz:

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

   Windows PowerShell'de ilk iki satırın yerine `py -3.12 -m venv .venv` ve `.venv\Scripts\Activate.ps1` yazılır.
   PowerShell bu betiği çalıştırmaya izin vermezse Komut İstemi'nde (cmd) `.venv\Scripts\activate.bat` kullanılabilir.

3. Arayüz paketlerini kurun:

   ```bash
   npm --prefix frontend ci
   ```

4. Ollama açıkken soru-cevap modelini indirin (yaklaşık 5 GB):

   ```bash
   ollama pull qwen3:8b
   ```

   Bu adım yalnızca Soru-Cevap sekmesi içindir. Ollama kurulu değilse Arama ve Karşılaştırma yine çalışır.

## Veri ve model hazırlığı

Nihai veri (2.262 ihale) `data/processed` klasöründe hazırdır, indirme gerekmez. İki arama indeksi bir kez kurulur:

```bash
uv run python -m backend.retrieval.build_bm25
uv run python -m backend.retrieval.prepare_hikmet build --docs data/processed/docs.jsonl --chunks data/processed/chunks.jsonl --dense-index data/index/dense_e5 --revision d128750597153bb5987e10b1c3493a34e5a4502a
```

İkinci komut E5 modelini indirir (yaklaşık 1,1 GB) ve FAISS indeksini kurar, birkaç dakika sürebilir. `--revision` modelin sürümünü sabitler.
`data/index/dense_e5` klasörü zaten varsa komut durur; yeniden kurmak için önce bu klasörü silin.
Veri değişirse iki indeks de yeniden kurulmalıdır, eski indeks yüklenmez.

## Çalıştırma

1. API'yi başlatın. İlk açılışta yeniden sıralama modeli indirilir (yaklaşık 2,1 GB):

   ```bash
   uv run uvicorn backend.api.main:app
   ```

   `Application startup complete` yazısı çıkınca API hazırdır. Adresler `http://localhost:8000/docs` sayfasında denenebilir.

2. Arayüzü ikinci bir terminalde, yine proje klasöründe başlatın:

   ```bash
   npm --prefix frontend run dev
   ```

3. Tarayıcıda `http://localhost:5173` adresini açın. Arama, Karşılaştırma ve Soru-Cevap sekmeleri görünür.
   Örnek arama: "bisiklet yolu yapımı", örnek soru: "Su sayacı alımının ihale tarihi nedir?"

## Proje yapısı

```text
backend/ingest       veriyi indirme ve hazırlama
backend/retrieval    BM25, FAISS, RRF, yeniden sıralama ve arama motoru
backend/rag          kaynak gösteren cevap üretimi
backend/api          FastAPI adresleri
backend/eval         etiketleme, metrikler, deneyler, insan-LLM uyumu
frontend             React arayüzü
data/processed       nihai veri
data/qrels           test sorguları ve puanlar
docs                 teknik rapor (RAPOR.md), veri biçimi ve deney sonuçları
tests                Python testleri
```

## Verinin hazırlanışı

Nihai veri 27 Aralık 2026'da bu iki komutla üretildi ve donduruldu. Kaynak zamanla değiştiği için komutlar yeniden çalıştırılmaz:

```bash
uv run python -m backend.ingest.fetch_izmir    # açık veriyi data/raw klasörüne indirir
uv run python -m backend.ingest.prepare        # data/processed altında docs.jsonl ve chunks.jsonl üretir
```

Servis istek sınırı uyguladığı için indirme yavaş yapılır. `prepare`, veri sürümünü karşılaştırmak için iki dosyanın SHA-256 değerini yazar.

## Etiketleme

Dense indeks ve `data/qrels/queries.jsonl` hazır olmalıdır. Ollama açık olmalı ve `gemma3:12b` indirilmiş olmalıdır.

```bash
uv run python -m backend.retrieval.build_bm25 --stem all    # üç gövdeleme seçeneğinin BM25 indeksleri
uv run python -m backend.eval.labeling pool      # deneylerdeki bütün ayarların sonuçlarını havuzlar
uv run python -m backend.eval.labeling judge     # havuzu yerel modele puanlatır, qrels.json üretir
uv run python -m backend.eval.labeling sheets    # üç kişi için aynı 99 çiftlik kör puanlama dosyaları
uv run python -m backend.eval.labeling check --results <deney klasörü>    # deney bu havuzla mı yapılmış, puansız ihale var mı
```

Dense indeks yukarıdaki gibi `--revision` ile kurulmuş olmalıdır. Deneylerde yeniden sıralama modelleri de `pool.json` içindeki `reranker_revisions` sürümleriyle, `--reranker MODEL@SÜRÜM` biçiminde verilir.

`judge` saatler sürebilir (Apple M4'te 2.443 çift yaklaşık 6 saat); durdurulursa aynı komut kaldığı yerden devam eder. Var olan havuzun, `qrels.json` dosyasının ve insan puanlama dosyalarının üzerine yazılmaz; başka bir model denemek için `--folder` ile ayrı klasör kullanılır.
Herkes `data/qrels/human/<ad>.csv` dosyasında yalnızca `grade` sütununu doldurur ve bitirene kadar modelin veya diğerlerinin puanlarına bakmaz.

## Arama deneyleri

Etiketleme bitmiş, `data/qrels/qrels.json` oluşmuş olmalıdır. Etiketlemeden sonra indeksler yeniden kurulmaz: BM25 indeksinin dosyaları her kurulumda değiştiği için `run_stemming` ve `labeling check` yeni indeksi kabul etmez.

```bash
uv run python -m backend.eval.run_experiments --docs data/processed/docs.jsonl --chunks data/processed/chunks.jsonl --dataset-manifest data/processed/dataset_manifest.json --queries data/qrels/queries.jsonl --qrels data/qrels/qrels.json --bm25-index data/index/bm25_snowball --dense-index data/index/dense_e5 --reranker BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e --reranker cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@1427fd652930e4ba29e8149678df786c240d8825 --both-thresholds --output-dir docs/results/hikmet_final
uv run python -m backend.eval.run_stemming --output-dir docs/results/govdeleme
uv run python -m backend.eval.run_casing --output <yeni dosya>
```

İlk komut ana deneydir: dört arama yöntemini 60 sorguyla karşılaştırır, ayrıca RRF sabitini, yeniden sıralama derinliğini ve iki yeniden sıralama modelini dener.
Sonuçlar iki klasöre yazılır: `threshold_1` 1 ve 2 puanlı, `threshold_2` yalnızca 2 puanlı ihaleleri ilgili sayar. İkinci komut üç gövdeleme seçeneğini karşılaştırır.
Üçüncü komut bir ek denemedir: E5'e ve yeniden sıralama modeline küçük harfli metin verilirse sonuçların nasıl değiştiğini ölçer (rapor, Bölüm 8.2). Kayıtlı sonucu `docs/results/buyuk_harf.json` dosyasındadır.
Çıktı zaten varsa komutlar durur. Ana deney Apple M4 işlemcide yaklaşık 9 dakika sürdü; Apple işlemcili Mac'te sona `--device mps` eklenince yaklaşık 7 dakika. Ek deneme `--device mps` ile yaklaşık 5 dakika sürdü.

## İnsan-LLM uyumu ve grafikler

```bash
uv run python -m backend.eval.agreement                          # insan ve model puanlarının uyumu (Cohen's kappa)
uv run python -m backend.eval.plots --run-dir <deney klasörü>    # rapordaki sonuç grafikleri
```

Uyum için `qrels.json` ve üç kişinin doldurduğu puan dosyaları, grafikler için `run_experiments` çıktısının klasörü gerekir.
Sonuçlar `docs/results` klasörüne yazılır. Eksik veya geliştirme verisiyle yapılmış bir deneyden grafik çizilmez.

## RAG deneyi

Soru-cevap bölümünün 20 soruya verdiği cevaplar ve elle verilen puanlar `docs/results/rag_answers.json` dosyasındadır.

```bash
uv run python -m backend.eval.rag_experiment summary                        # kayıtlı puanlardan rapordaki tabloyu yazdırır
uv run python -m backend.eval.rag_experiment run --output <yeni dosya>      # 20 soruyu sisteme yeniden sorar
uv run python -m backend.eval.rag_experiment grade --output <yeni dosya>    # yeni cevapları tek tek gösterip puanlatır
```

`run` için Ollama açık, iki indeks de kurulmuş olmalıdır. Puanlar silinmesin diye var olan dosyanın üzerine yazılmaz, bu yüzden `--output` ile yeni bir ad verilir.
Puanlama kuralı `backend/eval/rag_experiment.py` dosyasının başında yazar.

## Testler

```bash
uv run python -m unittest discover -s tests
node --test "frontend/tests/*.mjs"
```

Kod değişen her PR'da GitHub, kurulumu, testleri ve bir örnek aramayı temiz bir Windows ve Linux bilgisayarda dener: `.github/workflows/kurulum.yml`

## Çalışma kuralları

- Herkes kendi hesabından ve kendi branch'inden çalışır, `main`'e PR ile girilir.
- PR'ları sırayla inceliyoruz: Enes'inkini Hikmet, Hikmet'inkini Efe, Efe'ninkini Enes.
- Önceki çalışmadan alınan kod PR açıklamasında belirtilir.
- `requirements.txt` elle düzenlenmez, bağımlılık değişince yeniden üretilir: `uv export --no-hashes --no-dev -o requirements.txt`
- Veri formatı: [docs/VERI-FORMATI.md](docs/VERI-FORMATI.md)

## Veri kaynağı

Veri, İzmir Büyükşehir Belediyesi'nin
[Sonuçlanan İhale Bilgileri](https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri) veri setinden alınır
([CC BY 4.0](https://acikveri.bizizmir.com/tr/license)). Ayrıntılar: [data/processed/KAYNAK.md](data/processed/KAYNAK.md)

