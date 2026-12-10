# MDORM 0.1.145.dev0 yükseltme notu

DEV içindir. Yalnız maskeli ya da sentetik veri DEV veritabanına girer.

## 10 Aralık 2026 geçişi

DEV sunucusu 0.1.100.dev0 sürümünden bu kod tabanına yerinde dosya değiştirmeden geçirildi. Yeni kod ayrı klasöre kuruldu, veritabanı önce bir kopyada (`mdorm_restore_145`) denendi, sonra asıl veritabanı 0032'den 0066'ya göç ettirildi. Kesinti 1 dakika 51 saniye. Geri dönüş gerekmedi.

## Yol

1. Şifreli yedek (`Yedek-Veritabani.ps1`) ve `-Dogrula`.
2. Eski uygulamayı durdur. PostgreSQL açık kalır.
3. Düz döküm (`pg_dump -Fc`), özetini kaydet.
4. Süper kullanıcıyla `deploy/sql/01_extensions.sql` (pgcrypto dahil) ve `03_cluster_attest.sql`.
5. Sahip rolüyle `alembic upgrade head`. `MDORM_MIGRATION_MODE=yerinde` ve veritabanı, port, veri dizini korumaları açık.
6. Sahip rolüyle `deploy/sql/02_grant_app.sql`, kip `yerinde`.
7. Karar ve sağlık biletlerini üret. Uygulamayı uygulama rolüyle başlat.
8. `/v1/health`, `audit verify`, satır sayıları.

Prova kopyasının adı `^mdorm_restore_[a-z0-9_]{1,24}$` kalıbına uymalıdır.

## Geri dönüş

Veritabanını yeniden adlandır, `template0` üzerinden yeniden oluştur (UTF8, ICU tr-TR), 3. adımdaki dökümü geri yükle, eski uzantı, tanık ve yetki betiklerini çalıştır, eski uygulamayı başlat. Geçişten sonra girilen veri kaybolur.

## Bilinen boşluk

- Otomatik başlangıç yok. Makine yeniden başlarsa PostgreSQL ve uygulama elle başlatılır.
- Windows yerinde yükseltme betikleri (`Guncelle-MDORM.ps1`, `Goc-MDORM.ps1`) bu sürümle denenmedi.
- TLS ve parola girişi DEV sunucusunda henüz açılmadı.
