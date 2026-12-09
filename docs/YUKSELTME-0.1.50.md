# MDORM 0.1.50.dev0 yükseltme notu

DEV/test içindir. Üretim, UAT veya 86 madde kabulü değildir. Canlı 0.1.3 köküne bu notla bağlanılmaz. Yeni Alembic göçü yoktur. 0.1.49 zinciri `0001_wp00` … `0017_urun` durur. 0.1.49 kopyası şema olarak 0.1.50 ile aynıdır; yükseltme kod ve betik değişimidir.

`alembic upgrade head` yine `0017_urun` olur. Ardından `deploy/sql/02_grant_app.sql` uygulanır. Yeni tablo ve yeni `GRANT` yoktur. `DELETE` yoktur. Güvenlik kapısı yalnız `mdorm_dev` veya `mdorm_restore_*` kopya adını kabul eder.

## Davranış

Resmi ürün listesi `GET /v1/anaveri/malzeme` ve resmi lokasyon listesi `GET /v1/locations` yalnız `ONAYLI` satır döner. Taslak lokasyon `GET /v1/locations?durum=TASLAK` ile görülür.

Taslak veya onaysız ana kayda tehlike, kategori, GTIN, Logo eşlemesi, organizasyon ardılı veya lokasyon bağı yazılmaz. Yanıt `422` olur.

## Windows

Varsayılan sahne `$env:USERPROFILE\MDORM-STAGE` dir. Betik bu klasörü oluşturmaz. `C:\TEMP` varsayılanı kalkmıştır. Güvenlik duvarı, PATH, hizmet ve kayıt defteri değişmez.
