# TenderAI ortak veri formatı (sürüm 1)

Örnek dosyalar `data/sample/` klasöründedir: `docs.jsonl` (her satırda bir ihale) ve `chunks.jsonl` (her satırda bir metin parçası). Bütün dosyalar UTF-8'dir.

## ID yapısı

- **`doc_id`**: Kaynaktaki ihale numarası (`IhaleId`). Sayı gibi görünse de her yerde **string** olarak tutulur. Örnek: `"6177"`
- **`chunk_id`**: `<doc_id>_<sıra>`. Sıra 0'dan başlar. Örnek: `"6177_0"`
- Parçanın ilanını bulmak için `chunk_id` bölünmez, `chunks.jsonl` içindeki `doc_id` alanı kullanılır.
- Değerlendirme etiketleri `doc_id` düzeyindedir.
- `doc_id` ve `chunk_id` tekildir. Kaynak API'nin her sayfada yinelediği `IhaleId` 0 olan kayıt veriye alınmaz.

## `docs.jsonl`

| Alan | Tür | Açıklama |
|---|---|---|
| `doc_id` | string | İlan ID'si |
| `ad_no` | string | Kaynaktaki ilan kodu, yoksa `""` |
| `title`, `institution`, `city`, `county` | string | Başlık, kurum, il, ilçe |
| `tender_type`, `procedure` | string | İhale türü ve usulü |
| `tender_date` | string | `GG.AA.YYYY SS:DD` |
| `ikn` | string | İhale Kayıt Numarası |
| `categories` | string listesi | Portal kategorileri |
| `url` | string | İhalenin sayfası: `https://eislem.izmir.bel.tr/tr/IhaleSonucDetay/<doc_id>` |
| `text` | string | Kayıttaki bilgilerden oluşturulan metin |

`ad_no`, `county`, `tender_type`, `procedure`, `tender_date` ve `ikn` boş string (`""`) olabilir. `categories` boş liste olabilir.

## `chunks.jsonl`

| Alan | Tür | Açıklama |
|---|---|---|
| `chunk_id` | string | Parça ID'si |
| `doc_id` | string | Parçanın ait olduğu ilan |
| `text` | string | `Başlık. Kurum. İl.` + ihale metni |

200 kelimeyi aşan metinler 50 kelime örtüşen parçalara bölünür. İzmir kayıtları kısa olduğu için tek parçadır. BM25 ve dense arama aynı `text` alanını kullanır.

## BM25 modülü

```python
BM25Retriever.build(chunk_ids: list[str], texts: list[str], stem_mode: str = "snowball")
BM25Retriever.load(path: Path, chunk_ids: list[str], texts: list[str] | None = None)
retriever.save(path: Path)
retriever.search(query: str, k: int = 200) -> list[tuple[str, float]]
```

- **Girdi:** ham sorgu metni. Küçük harfe çevirme, durak kelime temizliği ve gövdeleme modülün içinde yapılır.
- **Çıktı:** `(chunk_id, skor)` listesi, skora göre büyükten küçüğe. Örnek: `[("6492_0", 2.15), ...]`
- Yalnızca skoru 0'dan büyük parçalar döner. Sonuç `k`'dan kısa olabilir, eşleşme yoksa `[]` döner.
- Sonuçlar **parça** düzeyindedir. İlan düzeyine arama motoru indirger: ilanın sırası, en iyi parçasının sırasıdır.
- BM25 skorlarının üst sınırı yoktur ve dense skorlarıyla doğrudan toplanmaz. RRF yalnızca sıraları kullanır.
- `load` çağrısındaki `chunk_ids`, indeks oluşturulurken kullanılan sırayla aynı olmalıdır (`chunks.jsonl` sırası). Hash kontrolü farkı yakalar ve `ValueError` verir. Metinlerin de kontrol edilmesi için `texts` verilir.

Dense modülünün `search` fonksiyonu da aynı biçimde `(chunk_id, skor)` listesi döndürürse birleştirme kolaylaşır.

## Arama API'si

`GET /api/search?q=<sorgu>&mode=<yöntem>&k=10`

- `mode`: `bm25`, `dense`, `hybrid` veya `hybrid_rerank`
- Cevap, aşağıdaki `/api/compare` cevabında tek bir yöntemin içeriğiyle aynıdır: `query`, `mode`, `results`, `timings`.

## Karşılaştırma API'si

`GET /api/compare?q=<sorgu>&k=10` (`k`: 1-20)

```json
{"query": "...", "modes": {"bm25": {}, "dense": {}, "hybrid": {}, "hybrid_rerank": {}}}
```

Her yöntemin içinde `query`, `mode`, `results` ve `timings` bulunur.

- `results` alanları: `rank`, `doc_id`, `score`, `title`, `institution`, `city`, `tender_type`, `procedure`, `tender_date`, `ikn`, `url`, `chunk_id`, `passage`, `bm25_rank`, `dense_rank`
- `bm25_rank` ve `dense_rank`: ilanın o yöntemdeki sırası. Yöntem çalışmadıysa veya ilanı bulmadıysa `null`.
- `timings` alanları milisaniyedir: `bm25_ms`, `dense_ms`, `fusion_ms`, `rerank_ms`, `total_ms`. Yalnızca çalışan aşamalar bulunur.
- `score` değerleri yöntemler arasında karşılaştırılmaz, ölçekleri farklıdır.

## Test sorguları (`queries.jsonl`)

```json
{"qid": "q01", "query": "...", "type": "semantic", "subtype": "synonym", "target_doc_id": "6177"}
```

- `type`: `lexical` (kelime eşleşmeli), `semantic` (anlamsal), `constrained` (kısıtlı)
- `subtype`: yalnızca `semantic` sorgularda bulunur
- `target_doc_id`: yalnızca `semantic` sorgularda, sorgu yazılırken hedeflenen ilan. İlgililik etiketi yerine geçmez.

| `subtype` | Tanım | Adet |
|---|---|---|
| `synonym` | En az bir anahtar kelime eş anlamlısıyla değiştirilir. Hedef ilanla ortak başka kelime kalabilir. | 10 |
| `no_overlap` | Durak kelimeler çıkarılıp gövdeleme yapıldıktan sonra sorgu ile hedef ilanın parçaları arasında ortak kelime kalmaz. | 10 |

Kişi başı dağılım (`synonym` + `no_overlap`): Enes 4 + 3, Hikmet 3 + 4, Efe 3 + 3.

`no_overlap` koşulu gözle değil kodla kontrol edilir. Sonuçlar iki alt grup için ayrı ayrı ve 20 anlamsal sorgunun tamamı için raporlanır. Alt gruplar 10'ar sorgu olduğu için aralarındaki farklar kesin sonuç gibi yorumlanmaz.

## Değişiklik kuralı

Bu format üç kişinin onayıyla değişir. Değişiklik ayrı bir PR'da yapılır.
