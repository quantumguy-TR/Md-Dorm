# MDORM 0.1.127.dev0 değişiklik notu

DEV içindir. Kabul iddiası yoktur. Yeni göç `0053_kart_yazi`.

- Uygulama rolü onaylı kart ekleyemez ve kartın taraf, onay ve durum sütunlarını değiştiremez.
- Aday bağlama yalnız eşleşen YENİ kararını yazar. Çakışma 409 döner.
- Kredi eşiği API'den ondalık olarak yazılır. NaN 422 döner. Boş alan kayıtlı değeri silmez.
- Süresi olmayan OIDC belirteci reddedilir. Bilinmeyen kullanıcı kapatması 404 döner.
- `0051` inişi sözleşme bağını indekssiz üç sütunlu çakışmaya geri alır.
