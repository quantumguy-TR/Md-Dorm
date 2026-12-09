# MDORM 0.1.78.dev0 değişiklik notu

DEV içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Canlı Apivom çağrısı yoktur. Head `0023_clm_dogrulama` olur. `official_proof` kilitli kalır. CLM doğrulama sözleşmesi `docs/clm-dogrulama-sozlesmesi.json` dosyasındadır.

Apivom Atlas bağlayıcısı varsayılan kapalıdır. Anahtar yalnız ortam veya dosyadandır. Kart 01 kabul, Kart 03 risk ve temsil, Kart 04 imza, şube kartı ayrıdır. `force=true` yalnız açık istekte, `force_neden` ile gider ve günlük bütçeye yazılır. Günlük bütçe ve bakiye sorguyu keser. Sicil altın kaydı değiştirmez. Sapma dört göz görevi açar. Temsilciler onay bekleyen taslaktır. Kanıtta yanıt özeti, kaynak, zaman, kart ve maliyet durur. Kişisel numara 2+2 maskelenir.

`CLM_OKUYUCU` doğrulama yazamaz (`403`). `CLM_DOGRULAYICI` ayrı sır dosyasındadır ve yalnız doğrulama uçlarını kullanır. Hız ve günlük tavan belirteç başınadır. Denetim rolü yazar, belirteci yazmaz.

Bu ek dilimde tam pytest yeniden koşulmadı. `test_clm_dogrulama_078`, okuyucu `POST /sirketler` 405, pin, kaplama ve PowerShell çıktı testleri geçti. Yukarıdaki 309 sayısı son tam koşudur.

`pg_restore --exit-on-error` yerinde geri almadadır. `55432` gömülü port olarak da reddedilir. `Invoke-MdrmNative` varsayılan süresi 600 saniyedir.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. Tam koşu iki bölümde çıkış 0 verdi: 308 geçti, 6 atlandı, 314 toplandı. CLM sözleşmesi testi sonradan eklendi ve geçti. Birleşik: 309 geçti, 0 kaldı, 6 atlandı, 315 toplandı. Atlananlar: beş göç URL'si (`MDORM_MIGRATE_DATABASE_URL_OWNER` yok) ve RabbitMQ laboratuvarı (adres yok). Atlama geçti sayılmaz.
