# MDORM 0.1.169.dev0 yükseltme notu

DEV içindir. Göç: `0080_finans_aktarim` → `0081_kisi_kurum_bag` (iki yeni tablo, iki CHECK genişlemesi; var olan veri değişmez).

1. Süren işlem olmadığını doğrula. Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. `alembic upgrade head`, ardından `deploy/sql/02_grant_app.sql`.
3. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
4. Doğrula: `kisi_kurum_bag`, `kisi_kurum_bag_olay` var ve boş; mdorm_app yalnız SELECT/INSERT.
5. İsteğe bağlı: `mdorm kisi oner --kuru` ile öneri sayısını gör. Günlük görev: `mdorm kisi yetki-denetle`.

Geri dönüş: uygulamayı durdur, `alembic downgrade 0080_finans_aktarim` (bağlar ve BIREYSEL_MUSTERI rolleri silinir), başlatıcıyı önceki klasöre çevir.
