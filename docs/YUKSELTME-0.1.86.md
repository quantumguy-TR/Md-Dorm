# MDORM 0.1.86.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Head paket içindeki Alembic betiklerinden okunur; şu an `0026_butce_satir`. Canlı çağrı yoktur.

0.1.85 geri alma düzeltmesi durur. 0.1.84 incelemesinin düşük notları kapanır.

## Maske, kanıt ve süre

İzin listesi yalnız tam yoldur. `Kod`, `Durumu`, `Il` ve zarf alanları kişi grubunun içinde maskelenir. Merkez unvanı, durumu ve MERSİS numarası açık kalır. Kanıt yazılamazsa `kanit_id` boştur; `GET .../dogrulama/son` bu çağrı için `404` döner. `(yeniden deneme + 1) × zaman aşımı` on dakikalık ayırmadan kısa olmalıdır. Uygunsuz değer açılışta reddedilir. Bütçe doluyken dönen ücretsiz önbellek en çok `MDORM_APIVOM_CACHE_MAX_AGE_DAYS` gün yaşındadır; varsayılan 30 gündür. Daha eskisi `429 BUTCE` olur.

## Ara katman

Kimlik ve anonim denetim `correlation` ara katmanında iş parçacığındadır. Olay döngüsü bu veritabanı çağrılarını beklemez.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. Tam `pytest tests` çıkış 0: 349 geçti, 0 kaldı, 0 hata, 1 atlandı, 350 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
