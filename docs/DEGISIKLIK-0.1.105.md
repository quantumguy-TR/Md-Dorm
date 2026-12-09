# MDORM 0.1.105.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı ve Nexus yazımı yoktur. 0.1.104 durur. Head `0037_karar_kume` durur. Kaynak katalog sayıları değişmez.

- Geri alma daraltılmış yetkiyi çalışma dosyasına yazar ve `psql` ile uygular. Paket dosyası değişmez. Uygulama rolünün `SELECT` yetkisi doğrulanırsa çıkış 2'dir.
- Karar değeri yalnız `ONAY` veya `RED` olabilir. API ve veritabanı fonksiyonu başka değeri reddeder.
- Karar anahtarı Windows'ta diğer sırlarla aynı ACL ile kapanır ve yazımdan sonra doğrulanır.
- Kullanılmayan imza numarası oturuma bağlıdır ve 120 saniye sonra düşer. Rol adı ayırıcı içeremez.
- Ağ açıkken kimliği olmayan sağlık hata kodu sızdırmaz.
- Paket örneklerinde kullanıcı profil yolu yoktur. Yer tutucu `$kok`, `$paket` ve `$profil` kullanılır.
