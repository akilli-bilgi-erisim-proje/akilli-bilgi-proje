# TenderAI

Kamu ihalelerinde doğal dille arama yapan hibrit bilgi erişim sistemi. BM25 ve anlamsal aramayı RRF ile birleştirir,
sonuçları cross-encoder ile yeniden sıralar ve yerel bir dil modeliyle kaynak gösteren cevaplar üretir.

> Geliştirme aşamasında. Modüller ayrı PR'larla ekleniyor.

## Ekip ve modüller

| Üye | Modüller |
|---|---|
| Enes Gülenç | `backend/ingest`, Türkçe ön işleme ve BM25 (`backend/retrieval`), etiketleme (`backend/eval`) |
| Hikmet Özdemir | FAISS, RRF, reranker, arama motoru (`backend/retrieval`), metrikler ve deneyler (`backend/eval`) |
| Efe Dizici | `backend/rag`, `backend/api`, `frontend`, insan-LLM uyumu ve grafikler (`backend/eval`) |

## Kurulum

Gereksinimler: [uv](https://docs.astral.sh/uv/), Node.js 24 ve üstü, [Ollama](https://ollama.com). Python 3.12'yi uv kendisi kurar.

```bash
uv sync
```

Soru-cevap için dil modeli bir kez indirilir (yaklaşık 5 GB), Ollama açık olmalıdır:

```bash
ollama pull qwen3:8b
```

uv kullanmadan, Python 3.12 ile:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` elle düzenlenmez. Bağımlılık değişince yeniden üretilir:

```bash
uv export --no-hashes --no-dev -o requirements.txt
```

Nihai veri eklenene kadar örnek veriyle çalışmak için (macOS/Linux):

```bash
export TENDERAI_DATA_DIR=data/sample
```

## Veriyi hazırlama

```bash
uv run python -m backend.ingest.fetch_izmir    # açık veriyi data/raw klasörüne indirir
uv run python -m backend.ingest.prepare        # data/processed altında docs.jsonl ve chunks.jsonl üretir
```

Servis istek sınırı uyguladığı için indirme yavaş yapılır. `prepare`, veri sürümünü karşılaştırmak için iki dosyanın SHA-256 değerini yazar.
Veri dondurulduktan sonra bu adımlar yeniden çalıştırılmaz, çünkü kaynak zamanla değişir.

## BM25 indeksi

```bash
uv run python -m backend.retrieval.build_bm25               # snowball
uv run python -m backend.retrieval.build_bm25 --stem all    # gövdeleme deneyi için üç indeks
```

İndeksler `data/index/bm25_<gövdeleme>` klasörüne yazılır. Veri değişirse yeniden oluşturulmalıdır, eski indeks yüklenmez.

## Dense indeks

Örnek veride, önce kullanılmayan bir indeks klasörü seçerek:

```bash
uv run python -m backend.retrieval.prepare_hikmet build \
  --docs data/sample/docs.jsonl --chunks data/sample/chunks.jsonl \
  --dense-index data/index/dense_e5 --device cpu
```

Komut E5 modelini indirip FAISS indeksi oluşturur. İndeks klasörü önceden
var olmamalıdır; veri veya model değişirse ayrı bir indeks oluşturun. Nihai
veri hazır olduğunda dosya yollarını o veri sürümüne göre değiştirin.

## API

Önce BM25 ve dense indeksleri kurulmalıdır. Örnek veriyle:

```bash
TENDERAI_DATA_DIR=data/sample uv run uvicorn backend.api.main:app
```

Adresler `http://localhost:8000/docs` sayfasında denenebilir.

## Arayüz

API çalışırken ikinci bir terminalde, proje klasöründe:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

Arayüz `http://localhost:5173` adresinde açılır. `/api` istekleri `http://127.0.0.1:8000` adresindeki API'ye yönlendirilir.

## Etiketleme

Üç gövdeleme seçeneğinin BM25 indeksleri, dense indeks ve `data/qrels/queries.jsonl` hazır olmalıdır. Ollama açık olmalı ve `gemma3:12b` indirilmiş olmalıdır.

```bash
uv run python -m backend.eval.labeling pool      # deneylerdeki bütün ayarların sonuçlarını havuzlar
uv run python -m backend.eval.labeling judge     # havuzu yerel modele puanlatır, qrels.json üretir
uv run python -m backend.eval.labeling sheets    # üç kişi için aynı 99 çiftlik kör puanlama dosyaları
uv run python -m backend.eval.labeling check --results <deney klasörü>    # deney bu havuzla mı yapılmış, puansız ihale var mı
```

Dense indeks, `prepare_hikmet build` komutuna `--revision <sürüm>` eklenerek kurulmalıdır. Deneylerde yeniden sıralama modelleri de `pool.json` içindeki `reranker_revisions` sürümleriyle, `--reranker MODEL@SÜRÜM` biçiminde verilir.

`judge` saatler sürebilir; durdurulursa aynı komut kaldığı yerden devam eder. Var olan havuzun, `qrels.json` dosyasının ve insan puanlama dosyalarının üzerine yazılmaz; başka bir model denemek için `--folder` ile ayrı klasör kullanılır.
Herkes `data/qrels/human/<ad>.csv` dosyasında yalnızca `grade` sütununu doldurur ve bitirene kadar modelin veya diğerlerinin puanlarına bakmaz.

## İnsan-LLM uyumu ve grafikler

```bash
uv run python -m backend.eval.agreement                          # insan ve model puanlarının uyumu (Cohen's kappa)
uv run python -m backend.eval.plots --run-dir <deney klasörü>    # rapordaki sonuç grafikleri
```

Uyum için `qrels.json` ve üç kişinin doldurduğu puan dosyaları, grafikler için `run_experiments` çıktısının klasörü gerekir.
Sonuçlar `docs/results` klasörüne yazılır. Eksik veya geliştirme verisiyle yapılmış bir deneyden grafik çizilmez.

## Testler

```bash
uv run python -m unittest discover -s tests
node --test "frontend/tests/*.mjs"
```

## Çalışma kuralları

- Herkes kendi hesabından ve kendi branch'inden çalışır, `main`'e PR ile girilir.
- PR'ları sırayla inceliyoruz: Enes'inkini Hikmet, Hikmet'inkini Efe, Efe'ninkini Enes.
- Önceki çalışmadan alınan kod PR açıklamasında belirtilir.
- Veri formatı: [docs/VERI-FORMATI.md](docs/VERI-FORMATI.md)

## Veri kaynağı

Veri, İzmir Büyükşehir Belediyesi'nin
[Sonuçlanan İhale Bilgileri](https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri) veri setinden alınır
([CC BY 4.0](https://acikveri.bizizmir.com/tr/license)). Ayrıntılar: [data/sample/KAYNAK.md](data/sample/KAYNAK.md)

