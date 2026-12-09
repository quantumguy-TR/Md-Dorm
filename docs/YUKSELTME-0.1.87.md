# MDORM 0.1.87.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 87 madde kabulü değildir. Head paket içindeki Alembic betiklerinden okunur; şu an `0026_butce_satir`. Canlı çağrı yoktur.

0.1.86 durur. Bu paket çapraz sürüm geri almayı, ara `Geri alma ESIT` satırını ve sağlayıcı süre kapısını düzeltir.

## Geri alma

Yükseltmeden önce kurulumdaki `deploy/sql/02_grant_app.sql`, `backup/yerinde-onceki-grant.sql` olarak saklanır. Geri yükleme bu dosyayı kullanır. Olmayan tabloya `GRANT` yazılmaz (`to_regclass`). Var olan her tablo yetki alır ve raporda durur. Eski sürecin kendi denetimi olmayan tabloyu eksik saydığı için, başlatmadan önce kurulumdaki yetki dosyasında yalnız o satırlar yoruma alınır. Özgün dosya yedekte kalır. `Geri alma ESIT` yalnız eski sürüm `/v1/health` 200 ve beklenen sürümü döndükten sonra yazılır. Sağlık yoksa `KALDI` ve çıkış 1.

## Süre ve sözleşme

Ayırmadan sonraki bakiye okuması da süreye girer. En kötü toplam `(yeniden deneme + 2) × zaman aşımı` on dakikanın altında olmalıdır. `299/1` reddedilir. `nan`, `inf`, sıfır ve negatif zaman aşımı açılışta reddedilir. Üretilen OpenAPI `kanit_id` dizesinde `minLength` 1 vardır. Statik sözleşme ile fark 0 kalır.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests` çıkış 0: 351 geçti, 0 kaldı, 0 hata, 1 atlandı, 352 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
