# MDORM 0.1.115.dev0 değişiklik notu

Head `0039_acl_saglik` durur. Katalog sayıları değişmedi. Yayımlanmış göç baytları durur.

- Klon göçü bilet dosyalarını geçici dizine yazar. Canlı `sir\` özeti başta ve sonda karşılaştırılır.
- Windows sır dosyası `chmod` ile değil ACL ile kapanır. WinError 5 açık yazılır.
- Başarısız klon veritabanı otomatik silinmez.
