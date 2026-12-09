# MDORM 0.1.83.dev0 değişiklik notu

DEV dilimidir. Canlı Apivom, Nexus, CLM veya kamu çağrısı yoktur. 0.1.82 baş düzeltmesi durur.

- `POST /api/v1/taraf/{party_id}/dogrulama` düz işlevdir. Danışma kilidi olay döngüsünü tutmaz. Belge yükleme de veritabanı işini iş parçacığına bırakır.
- Bütçe ayrılamazsa sağlayıcı çağrılmaz ve `429 BUTCE` döner. Ayrım `reserved_usd` sütunundadır. On dakikayı aşan ayrım açılışta ve sonraki istekte düşer. Kanıt yazılamazsa harcanan ücret iade edilir.
- Kişi gruplarında, bilinmeyen gruplarda, merkez kişi alanlarında ve gazete metninde izinli iş alanı dışındaki dizgiler maskelenir.
- Üretilen OpenAPI istek gövdesini ve yanıt şemasını içerir. Fazla alan `422` olur.
- Yerinde plan testi `sudo` ve `psql` çağırmaz. Göç veritabanı `require_migrate_database` ile okunur.
- Yerel Python çocukları `PYTHONDONTWRITEBYTECODE=1` ile açılır. `-Plan` pakete `__pycache__` yazmaz.
