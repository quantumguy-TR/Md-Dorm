# MDORM 0.1.146.dev0 yükseltme notu

DEV içindir. Yalnız maskeli ya da sentetik veri DEV veritabanına girer.

Göç yok. 0.1.145'ten geçiş:

1. Yeni kodu ayrı klasöre aç.
2. Uygulamayı durdur. PostgreSQL açık kalır.
3. Sahip rolüyle `deploy/sql/02_grant_app.sql` (kip `yerinde`). Örnek parametre onayı için gereken sütun yetkisini verir.
4. Karar ve sağlık biletlerini üret, uygulamayı yeni klasörden başlat.
5. `/v1/health` sürümü `0.1.146.dev0` göstermeli; `audit verify`.

Geri dönüş: başlatma betiğini önceki kod klasörüne çevir. Verilen sütun yetkisi önceki sürüme zarar vermez.
