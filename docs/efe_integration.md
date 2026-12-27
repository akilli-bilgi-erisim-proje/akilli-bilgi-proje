# 27.12.2026 — Efe'nin yeni ortak API/React sözleşmesine uyarlama

- Python 3.12, Node 24+, venv ve ortak requirements.txt; React +
  TypeScript + Vite ve ortak package-lock.json. Efe iskeleti kuracak.
  Bu paket ortak requirements/package-lock, router/sekmeler, API istemcisi
  veya Enes/Efe'nin ekranlarını değiştirmez.
- GET /api/compare?q=...&k=10 (1–20). Cevap: query ve modes;
  bm25, dense, hybrid, hybrid_rerank. Her mod results ve timings.total_ms.
- Sonuçta Efe'nin alanları yeterli: rank, doc_id, title, institution, city,
  tender_date, ikn, url, passage, score, bm25_rank, dense_rank.
  Motor ayrıca chunk_id, tender_type, procedure verebilir. chunk_id
  RAG/kaynak parçası izlenebilirliği için saklanması önerilen opsiyonel alan.
  Nested query/mode veya ek zaman alanları istenirse korunabilir; gerekli
  değildir. UI her iki şekli kabul eder.
- UI ham skorları göstermiyor, yöntem sıralarını gösteriyor. URL tekil
  ihaleye işaret etmiyorsa "Kaynak sayfası" olarak gösteriliyor.
- Efe'nin ortak istemcisi, aşağıdaki tipte yükleyici sağlar. İstek/iptal
  yönetimi ekranın yeni sorgu ve unmount durumlarına göre AbortSignal alır.

```tsx
import ComparePage from "./features/compare/ComparePage";
import type { LoadComparison } from "./features/compare/compareData";
// apiCompare: Efe'nin ortak API istemcisi, örnek isim değil zorunlu fonksiyon.
const loadComparison: LoadComparison = (q, k, { signal }) => apiCompare(q, k, { signal });
<ComparePage loadComparison={loadComparison} />
```

İzmir geliştirme verisiyle örnek sonuç ekranı:
Ekte ayrıca verilen mock karşılaştırma JSON'u gerçek model sonucu değildir.
Efe kendi ortak API istemcisinden mock JSON'u döndürdüğünde veya initialData
prop'u ile başlangıç sonucunu verdiğinde developmentMode=true ve
attribution=example.source_attribution kullanmalıdır. Bu modda ölçülmemiş
süreleri ekran gerçek milisaniye sonucu gibi göstermez. Veri/JSON kaynak
dosyaları ortak GitHub kod deposuna konulmaz.

```tsx
<ComparePage loadComparison={loadComparison}
  initialData={example}
  developmentMode
  attribution={example.source_attribution}
/>
```

## İzmir örneği / kaynak atfı

İzmir Büyükşehir Belediyesi, Sonuçlanan İhale Bilgileri.
https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri
https://acikveri.bizizmir.com/tr/license
CC BY 4.0: https://creativecommons.org/licenses/by/4.0/deed.tr

Resmî portal, veri setinde açık veri lisansı gösteriyor; lisans sayfası
atfın korunmasıyla kullanım ve uyarlamaya izin verildiğini belirtiyor.
Enes'in PR #1 içindeki data/sample örneğinde 0 kimlikli kayıt çıkarılmış,
15 benzersiz kayıt ve tekil detay URL'leri doğrulanmıştır. Yerel düzeltme
kopyasıyla dosya SHA-256 değerleri birebir aynıdır; tüm bağlantıların canlı erişilebilirliği bağımsız olarak
doğrulanmadığı için genel sonuç sayfası bağlantısı da korunur. Nihai
üretim verisini Enes düzenlemelidir.
Bu veri seti sonuçlanmış ihaleler içindir; aktif ihale kaynağı gibi
sunulmayacak. Nihai ders veri seti kararı öğretim elemanı ve ekip
teyidine bağlıdır. Geliştirme örneğinin tam SHA/izin kaydı
izmir_development_manifest.json; final gate bu dosyayı final veri olarak
kullanmayı reddeder.

## Test
Node 24+ ortamında `node --experimental-strip-types --test frontend/tests/hikmet-compare.test.mjs`
çalıştırılabilir. Burada TypeScript sözleşme yardımcılarının çalışma testi
Node ile yapıldı; React/TypeScript tam Vite build'i ve ekran render'ı
ortak iskelet geldiğinde yapılmalıdır.
