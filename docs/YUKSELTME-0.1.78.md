# MDORM 0.1.78.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Yeni iş göçü `0022_apivom` ve `0023_clm_dogrulama` dir. Head `0023_clm_dogrulama` olur. Zincir `0001_wp00` … `0023_clm_dogrulama`. Canlı Apivom, Atlas, MERSİS, GİB veya TOBB çağrısı yoktur. API anahtarı depoya, günlüğe ve URL'ye yazılmaz.

0.1.77 durur. Ek olarak `pg_restore --exit-on-error` yerinde geri almada vardır. `55432` yalnız tam dizgi değil, boşluk ve gömülü port olarak da reddedilir. `Invoke-MdrmNative` varsayılan süresi 600 saniyedir. `pip`, `alembic upgrade head` ve prova pytest 7200 saniye ister.

## Apivom

Bağlayıcı varsayılan kapalıdır. `MDORM_APIVOM_ENABLED` yoksa veya anahtar yoksa durum `NOT_CONFIGURED` olur ve HTTP açılmaz. Anahtar yalnız `MDORM_APIVOM_API_KEY` veya `MDORM_APIVOM_API_KEY_FILE` ile gelir. Başlık adı `MDORM_APIVOM_AUTH_HEADER` ile değişir; varsayılan `x-api-key` dir. Taban adres `MDORM_APIVOM_BASE_URL` dir; varsayılan kılavuz adresi `https://atlas.apivom.com` dir. Rotalar `MDORM_APIVOM_ROUTE_KART01` ve kardeşleriyle değişir. Bakiye yolu `MDORM_APIVOM_ROUTE_BALANCE` dir. Kamuya açık sayfalardaki çelişen yollar tek doğru diye kilitlenmez.

Kart politikası: kabul Kart 01, risk ve temsil Kart 03, imza öncesi Kart 04, şube kartı ayrıdır. `force=true` yalnız açık istekte eklenir. Günlük tavan `MDORM_APIVOM_DAILY_BUDGET_USD` aşılırsa sorgu yok; bu veri sapması değildir. Bakiye kart ücretini karşılamazsa sorgu yok. 502 ve 503 sınırlı yinelenir. 401, 402, 403 ve 404 yinelenmez. Süre `MDORM_APIVOM_TIMEOUT_SEC` dir.

Sicil altın kaydın unvanını, durumunu, adresini, NACE kodunu, sermayesini ve temsil yetkisini üzerine yazmaz. Sapma `approval_task` açar. Temsilciler `apivom_representation_proposal` taslağıdır; yetki tablosuna kendiliğinden girmez. Kanıtta ham yanıtın SHA-256 özeti, kaynak, zaman, kart ve maliyet durur. Kişisel numara MDORM 2+2 maskesiyle yazılır. `official_proof` yanlış kalır; sonuç resmî belge değildir.

CLM Apivom'u çağırmaz. `CLM_OKUYUCU` salt okur ve `GET /api/v1/taraf/{party_id}/dogrulama/son` çağırır. `POST /api/v1/taraf/{party_id}/dogrulama` okuyucuya `403` döner. Yazı ayrı `CLM_DOGRULAYICI` belirteç dosyasındadır (`MDORM_CLM_DOGRULAYICI_TOKEN_FILE`). Belirteç `.env`, günlük ve URL'de yoktur. `force=true` istekte `force_neden` ister ve günlük bütçeye yazılır. Belirteç başına hız ve günlük tavan vardır. Her `POST` denetiminde rol `CLM_DOGRULAYICI` dur. Sözleşme `docs/clm-dogrulama-sozlesmesi.json` (JSON Schema draft 2020-12) dosyasındadır. `resmi_belge` her yanıtta yanlıştır. Ham sicil, ortak ve temsilci kişi verisi CLM yanıtında yoktur.

Kaplama bütün kaynak özetlerini kopyadan önce doğrular. Uyuşmazlıkta kurulum dosyası değişmez. Yedek klasörü ve `kaplama-kok.txt` ilk dosyadan önce yazılır. Yarım kopya yedekten döner, yeni dosyalar silinir ve dosya özeti `Kaplama dosyalari ESIT` der. `Geri alma ESIT` yalnız veritabanı ve dosya birlikte doğrulanınca, son satırda basılır. `kaplama-kok.txt` yalnız yükseltme başarı cümlesinden hemen önce silinir. Kayıt yoksa kaplama başlamamış sayılır ve dosya değişmedi denir.

Deneme anahtarı `MDORM_PROVA_SAGLIK_HATASI=1` yalnız `MDORM_ENV=dev` ve port `8741` değilken `/v1/health` düşürür. Canlı 8741 bu anahtarı yok sayar. Kaynak dosyası elle bozulmaz. Prova, tek kullanımlık veritabanına `deploy/sql/01_extensions.sql` uygular. `pg_trgm` bu dosyadadır.

## Açık kalanlar

GİB unvan araması, periyodik tarama ve canlı kesim bu pakette yoktur. Temsil, adres, sermaye, iflas ve şube alt alan adları kamuya açık şemada yoktur; ham JSON kanıtta durur, uydurma alan kilitlenmez. `MDORM_EXTERNAL_LIVE_CALLS` hâlâ süreci durdurur.

## Geri alma

Elle geri alma `kaplama-kok.txt` dosyasını silmez. Dosya yükseltme başarı cümlesinden hemen önce silinir.

```powershell
& "$paket\deploy\windows\GeriAl-Yerinde.ps1" -YerindeGeriAl -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -BackupFile $yedekYol -OncekiManifest $onceki -OnayMetni $onay -AnahtarDosyasi $anahtar -YedekSha256 $yedekSha
& "$paket\deploy\windows\Durdur-MDORM.ps1" -YerindePaket -RuntimeRoot $kok -PgRoot $kok -IncludePostgres
```
