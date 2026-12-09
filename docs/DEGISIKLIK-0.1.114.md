# MDORM 0.1.114.dev0 değişiklik notu

Head `0039_acl_saglik` durur. Katalog sayıları değişmedi. Yayımlanmış göç baytları durur.

- Yönlendirilmiş stdin tek yardımcıdan, ham bayt olarak yazılır. Anahtar ve bayt süreçleri de bu yoldadır.
- Anahtar okuyucu baştaki tam BOM'u atar, sonra uzunluğu denetler.
- Belirsiz `CreationDate` yerel saattir. `app.pid` için 2 saniye tolerans vardır.
- Boş stdin JSON girişi hata verir.
- Uvicorn kilit testi istek sırasına bağlı sonuç listesi tutmaz.
