# MDORM 0.1.84.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Head paket içindeki Alembic betiklerinden okunur; şu an `0026_butce_satir`. Canlı çağrı yoktur. Windows betiklerinde yalnız `Kur-MDORM.ps1` sürüm satırı ve kaplama özeti değişti.

0.1.83 kilit ve çağrı öncesi 429 durur. Apivom açılmadan önce şu açıklar kapanır.

## Maske ve bütçe

İzin listesinde olmayan her metin ve metin listesi, kök ve şube dahil, maskelenir. Ücretli çağrının kanıtı yazılamazsa harcama bütçede kalır ve yanıt `HATA` olur; denetim yazılır. On dakikayı aşan ayırma satırı düşer, taze satır durur. Bütçe doluyken kayıtlı ücretsiz önbellek sağlayıcıya gitmeden 200 döner.

## Sözleşme ve yükleme

Üretilen OpenAPI `dogrulama`, `kart`, `kaynak` ve `resmi_belge` kısıtlarını içerir. Belge yükleme düz işlevdir; kimlik ve kayıt olay döngüsünde beklemez.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. Tam `pytest tests` çıkış 0: 342 geçti, 0 kaldı, 0 hata, 1 atlandı, 343 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
