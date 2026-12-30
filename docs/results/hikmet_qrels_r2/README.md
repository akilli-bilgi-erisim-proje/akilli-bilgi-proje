# Tamamlayıcı değerlendirme havuzu (r2)

Nihai veri ve 60 sorgu değişmedi. Orijinal 2.443 etiket aynen korunur; CPU koşusundaki sıralama farkı yüzünden ilk 10'a giren iki ek çift, aynı Gemma3:12b model digest'i ve puanlama yönergesiyle puanlandı. Bu puanlar insan etiketi değildir. Modelin text-only çalıştırılması, Ollama sürümü ve donanım farkı kayıtlıdır; bit düzeyinde eşdeğerlik iddia edilmez.

- [Ek yargılar](supplemental_judgments.jsonl), [provenans](supplemental_provenance.json).
- [r2 havuzu](pool.json), [r2 qrels](qrels.json), [qrels bilgisi](qrels_info.json), [sorgular](queries.jsonl).
- Ekip kararıyla ortak puan seti r2'dir; gövdeleme deneyi de bu setle yapıldı. Ortak değerlendirme dosyaları `data/qrels` altında, r2'nin oluşum kayıtları ise burada tutulur.
- Ana deney 11 farklı yapılandırmada 660 sorgu çalıştırmıştır; ortak ayarlar tekrar kullanılarak 14 varyant × 60 sorgu = 840 satır, her eşik için kaydedilmiştir. İki eşik aynı sıralamalar ve ölçüm süreleri üzerinden hesaplanmıştır.
- Her iki nihai çıktı resmi labeling check ile doğrulanmıştır. Çalışma parametreleri, model revizyonları ve hash'ler sonuç klasörlerindeki run_metadata.json dosyalarında yer alır.
