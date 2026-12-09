# MDORM 0.1.82.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Head paket içindeki Alembic betiklerinden okunur; şu an `0024_apivom_yetki`. Canlı çağrı yoktur. Windows betiklerinde yalnız `Kur-MDORM.ps1` sürüm satırı değişti.

0.1.81 durur. 0.1.79 Windows provası yerinde plan kapısında kaldı.

## Yerinde plan

`mdorm/yerinde.py` artık `HEAD = "0021_lokasyon"` yazmaz. Baş, `ScriptDirectory.get_current_head()` ile paket betiklerinden gelir. Kopya provasının `alembic` alanı bu başa eşit değilse plan `GOC` ile kapanır. `0023` veya `0024` başı bu yüzden reddedilmez.

## Sır dosyası ve havuz

Anahtar dosyası testi Windows'ta devralınan ACL'i ürünün `protect_private` yardımcısıyla kapatır. Ürün denetimi gevşetilmedi. `Prova-Pytest` aynı `conftest` ile `NullPool` kullanır ve uygulama kapanınca motoru bırakır. `test_ui` bağlantı yuvası hatası bu yoldan Windows'ta da kapanır. Stok `max_connections=100` ile tam pytest yeşildir.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. Tam `pytest tests` çıkış 0: 336 geçti, 0 kaldı, 0 hata, 1 atlandı, 337 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
