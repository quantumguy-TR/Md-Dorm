# MDORM 0.1.121.dev0 değişiklik notu

Head `0047_kimlik_zarf`. Katalog sayıları değişmedi. 0001–0046 göç baytları durur.

- Pasif OIDC kullanıcısı yeniden açılmaz. Pasif yerel giriş kapanır.
- Ayrıcalıklı hesabın ilk parolası açan BT'ye verilmez.
- OIDC kimliği `oidc:` önekidir. Yerel kimlikle çakışmaz.
- Uygulama rolü kullanıcı, yayın, iz ve olay kutusunu doğrudan yazamaz.
- Aktivasyon kartı aynı tarafa bağlıdır. Bilet uyuşmazlığı 403 döner.
- İz kaynağı gerçek yolu yazar.
