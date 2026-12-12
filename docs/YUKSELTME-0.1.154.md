# MDORM 0.1.154.dev0 yükseltme notu

DEV içindir. 0.1.153'ten bir göç vardır: 0073 (üç yeni tablo; var olan veri değişmez).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat; sağlık `hazir`; `audit verify`.

TOBB Şirket Kartı sorgusu için (ayrı onay, abonelikten sonra):

- `MDORM_TOBB_ENABLED=1`
- `MDORM_TOBB_KIMLIK_DOSYASI=<yalnız hizmet hesabının okuyabildiği dosya>`; içerik iki satır: `kodu=...` ve `sifre=...`. Dosyayı kullanıcı kendisi yazar; değer komut satırına, günlüğe ya da sohbete yazılmaz.
- `MDORM_TOBB_GUNLUK_BUTCE_TL=<üst sınır>`; ocak fiyat güncellemesinde `MDORM_TOBB_FIYAT_KART01..04` (varsayılan 2024 listesi 5/10/20/25 TL).
- Teknik belge farklı derse: `MDORM_TOBB_METOT` (POST), `MDORM_TOBB_GOVDE` (form | json), `MDORM_TOBB_PARAM_KODU` (Kodu), `MDORM_TOBB_PARAM_SIFRE` (Sifre), `MDORM_TOBB_PARAM_VKN` (VergiNo), `MDORM_TOBB_ROTA_KART0n`, `MDORM_TOBB_TABAN`.
- Sunucunun dış IP'si TOBB abonelik formuna sabit IP olarak yazılmalıdır.

İlk deneme: `sicil ayar`, `sicil bakiye`, sonra `sicil sorgula --kart KART04 --azami 10`, `sicil ozet`; ilk kayıtların ekranı ve `ham` alanı gözden geçirilip alan eşlemesi teyit edilir.

Geri dönüş: başlatıcıyı önceki klasöre çevir, `alembic downgrade 0072_dogum_hizi` (sicil satırları silinir).
