# MDORM 0.1.51.dev0 yükseltme notu

DEV/test içindir. Üretim, UAT veya 86 madde kabulü değildir. Canlı 0.1.3 köküne bu notla bağlanılmaz. Yeni Alembic göçü yoktur. Zincir `0001_wp00` … `0017_urun` durur. 0.1.50 kopyası şema olarak 0.1.51 ile aynıdır.

`alembic upgrade head` yine `0017_urun` olur. Ardından `deploy/sql/02_grant_app.sql` uygulanır. Yeni tablo ve yeni `GRANT` yoktur. `DELETE` yoktur. Güvenlik kapısı yalnız `mdorm_dev` veya `mdorm_restore_*` kopya adını kabul eder.

## Davranış

Tahsilat kanalı taslak bankaya, fiyat düğümü taslak ebeveyne bağlanmaz. Onay, kaydın bağlı referansı onaylı değilse tamamlanmaz. Ürün ağacı satırı ve rota adımı taslak başlığa yazılır; başlık onaylanmadan satır onaylanmaz.

Açık çalışma alanı `C:\TEMP` veya onun altı olamaz. İzinli kök kullanıcı profilinin altıdır. Varsayılan sahne `$env:USERPROFILE\MDORM-STAGE` kalır. Betik klasör oluşturmaz. Güvenlik duvarı, PATH, hizmet ve kayıt defteri değişmez.
