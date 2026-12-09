# MDORM 0.1.98.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.97 durur. Head `0030_oznitelik_kilit` durur. Kaynak katalog sayıları değişmez: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI.

- `POST /v1/oznitelik-degerleri` varlık türünü katalogla sınırlar. Tür katalogda değilse `422`. Varlık yoksa veya okunamıyorsa `404`. Boş kapsam `403`. Her yazma `audit_log` içine eski ve yeni değeri yazar.
- `GET /v1/oznitelik-degerleri` aynı kiracı kuralıyla okur.
- Öznitelik reddi genel karar ucundadır. Görevin durumu `ONAYLANDI` veya `REDDEDILDI` olur. Talebi açan karar veremez. Reddedilen ad yeniden istenebilir.
- Yayınlanmış öznitelik satırı uygulama rolüyle değiştirilemez. `oznitelik_deger` üzerinde uygulama rolünün `UPDATE` yetkisi `0030` göçünde kalkar.
- Boş karakter `422` döner. Ad en çok 200 karakterdir. Tarih `YYYY-AA-GG`, tam sayı ve mantıksal değer kendi tipindedir. Tam sayı ±2147483647 dışına çıkamaz.
- `PRM`, `VKN`, `TCKN`, eşik, pozisyon ve ödeme ile başlayan anahtar veya ad, yazımı normalize edilerek reddedilir.
- Yeni yazma uçları dakikada diğer yazma sınırıyla aynı hız kapısını kullanır. Aşım `429` ve `HIZ` döner.
- Kullanıcı özniteliği varken `0029` geri göçü yıkıcı kapı olmadan durur. Uyarı `docs/YUKSELTME-0.1.98.md` içindedir.
- İzlenebilirlik matrisine sekiz katalog ucu eklendi. Test fikstürü katalog kullanıcı satırını her koşudan önce temizler.
- Alan adlarındaki satır sonu tek boşluğa iner. `Hukuk ve Legal Operasyonlar (Sözleşme Yönetimi)` bu biçimde okunur.
