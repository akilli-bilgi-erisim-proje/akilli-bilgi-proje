# Kaynak ve lisans

- **Veri:** İzmir Büyükşehir Belediyesi, Sonuçlanan İhale Bilgileri
- **Adres:** https://acikveri.bizizmir.com/dataset/sonuclanan-ihale-bilgileri
- **Lisans:** İzmir Büyükşehir Belediyesi Açık Veri Lisansı (CC BY 4.0), https://acikveri.bizizmir.com/tr/license
- **Değişiklik:** 15 kayıt seçildi, alan adları ortak formata çevrildi. `text` alanı kayıttaki bilgilerden oluşturuldu. API'nin verdiği IP adresi ve kullanıcı numarası gibi alanlar çıkarıldı.

`url`, ihalenin belediye sitesindeki sonuç sayfasıdır ve `IhaleId` ile oluşturuldu. API'nin her sayfada yinelediği `IhaleId` 0 olan kayıt alınmadı. Kaynakta olmayan alanlar boş bırakıldı.
