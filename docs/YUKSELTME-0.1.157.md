# MDORM 0.1.157.dev0 yükseltme notu

DEV içindir. 0.1.156'dan bir göç vardır: 0076 (yeni tablo `uretim_firma_bag`; `aktarim_kod` durum kısıtı genişler, `hedef_id` sütunu; var olan veri değişmez).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat; sağlık `hazir`; `audit verify`.

Geçişten önce say (yazmaz): `aktarim uretim-terfi-say --firma 702`. Geçiş ekrandan, tüm kapsamlı ana veri birimi hesabıyla yapılır; öncesinde şifreli yedek alınır, çünkü asıl kayıtlar silinemez.

Geri dönüş (geçiş yapılmadıysa): başlatıcıyı önceki klasöre çevir, `alembic downgrade 0075_risk`. Geçiş yapıldıysa yalnız yedekten dönülür.
