# MDORM 0.1.83.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Head paket içindeki Alembic betiklerinden okunur; şu an `0025_butce_ayirma`. Canlı çağrı yoktur. Windows betiklerinde `Kur-MDORM.ps1` sürüm satırı, kaplama özeti ve `-Plan` sırasında `PYTHONDONTWRITEBYTECODE` değişti. Yükseltme ve geri alma akışı aynıdır.

0.1.82 baş düzeltmesi durur. `clm_dogrulama` yeniden düz `def` oldu. Olay döngüsü veritabanı ve HTTP beklemez.

## Kilit ve bütçe

Tek uvicorn işçisinde doğrulayıcı, okuyucu ve `/v1/health` aynı anda yanıt verir. Ayrılmayan bütçe sağlayıcıya gitmeden `429 BUTCE` döner. On dakikayı aşan ayrım sonraki istekte ve açılışta düşer. Kanıt yazılamazsa ücret yeni bağlantıyla iade edilir.

## Maske ve sözleşme

Kişi grupları, bilinmeyen gruplar, merkezdeki kişi alanları ve gazete metni varsayılan maskelidir. Üretilen OpenAPI gövde ve yanıt şemasını içerir. İstek modeli fazla alanı reddeder.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. Tam `pytest tests` çıkış 0: 340 geçti, 0 kaldı, 0 hata, 1 atlandı, 341 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
