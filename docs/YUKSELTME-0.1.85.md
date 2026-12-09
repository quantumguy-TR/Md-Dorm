# MDORM 0.1.85.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Head paket içindeki Alembic betiklerinden okunur; şu an `0026_butce_satir`. Canlı çağrı yoktur.

0.1.84 durur. 0.1.82 Windows provasında geri alma dosyayı eşitler, ardından eski sürüm `GRANT_EKSIK` ile dinlemez.

## Geri alma

`pg_restore --no-privileges` sonrası `deploy/sql/02_grant_app.sql` takas veritabanına `geri` kipiyle yeniden uygulanır. Elle GRANT yoktur. Uygulama rolü bağlanıp okumadan `ESIT` yazılmaz. Eski sürüm `/v1/health` 200 ve beklenen sürümü döndürmezse son satır `KALDI` olur ve çıkış 1'dir. `Geri alma ESIT` yalnız bundan sonra son satırdır.

Geri alınan sürecin `Start-Process` çağrısı `MDORM_PROVA_*` değişkenlerini devralmaz. `MDORM_PROVA_KAPLAMADA_KIR` kopya sırasında `Prova kaplama kirildi` cümlesini yazar.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. Tam `pytest tests` çıkış 0: 344 geçti, 0 kaldı, 0 hata, 1 atlandı, 345 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
