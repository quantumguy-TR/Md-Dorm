# MDORM 0.1.116.dev0 değişiklik notu

Head `0039_acl_saglik` durur. Katalog sayıları değişmedi. Yayımlanmış göç baytları durur.

- `bilet_oku` üst dizin kipini yalnız POSIX'te denetler. Windows dosya ACL'si ve reparse zinciriyle okur.
- Bilet okunamazsa günlük neden kodunu yazar. Bilet gövdesi yazılmaz.
- Canlı `sir\` karşılaştırması `prova-kaydet` öncesindedir. Fark varsa prova dosyası yazılmaz.
- `%TEMP%\mdorm-klon-*` ve taslak JSON başarıda ve başarısızlıkta silinir.
- Yazılamayan dosyanın `OSError` metni gerçek `WinError` ve `errno` değerini taşır.
- Canlı `sir\karar.bilet` olduğu gibi benimsenir.
