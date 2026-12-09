# MDORM 0.1.79.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Head `0023_clm_dogrulama` olur. Zincir `0001_wp00` … `0023_clm_dogrulama`. Canlı Apivom, Atlas, MERSİS, GİB veya TOBB çağrısı yoktur. API anahtarı depoya, günlüğe ve URL'ye yazılmaz. `official_proof` yanlış kalır.

0.1.78 durur. Bu not 0.1.78 bağımsız incelemesinin yüksek, orta ve ucuz düşük bulgularını kapatır.

## Kaplama

`Guncelle-Betik.ps1` kopya döngüsü `List[object]` üzerinde `@($plan)` kullanmaz. PowerShell 5.1 ve pwsh 7 bu birleşimde `Argument types do not match` üretir (PowerShell issue 27558). Döngü `$plan.ToArray()` ile yürür. Özet uyuşmazlığı kopyadan önce düşer; `kaplama-kok.txt` yazılmaz. Ortada kırma ve yazılamayan hedef, değişen dosyayı geri alır, eklenen dosyayı siler ve `Kaplama dosyalari ESIT` der. Bu cümle `Geri alma ESIT` içermez.

`Geri alma ESIT` yalnız tek satırdır ve en sonda basılır. Dosya geri alması doğrulanmış (ya da kaplama hiç başlamamış) ve veritabanı karşılaştırması eşit olmalıdır. `Yukselt-Canli.ps1` kararı bu son satıra bakar. Veritabanı düşünce son satır `KALDI` olur; 0.1.3 başlatılmaz.

`MDORM_PROVA_KAPLAMADA_KIR` kurulum `install-manifest.json` portuna bakar. Port yoksa, okunamazsa veya `8741` ise kırma uygulanmaz. `MDORM_ENV` `dev` veya `DEV` değilse uygulanmaz. `MDORM_PORT` ortam değişkeni bu kararı vermez. `MDORM_PROVA_SAGLIK_HATASI` yalnız bilinen dev portunda ve `8741` dışında çalışır. Port bilinmiyorsa sağlık düşmez.

## Apivom ve CLM

Günlük bütçe her ücretli taze çağrıyı sayar. `force` şart değildir. Önbellekten gelen yanıt ve `BULUNAMADI` bütçeye yazılmaz. Tavan dolunca HTTP `429` ve `BUTCE` döner; çağrı yapılmaz.

Sağlayıcı açık ve anahtar varken taşıma yoksa yanıt `HATA` olur, HTTP 500 değildir ve `POST` denetim satırı yazılır.

`MDORM_APIVOM_API_KEY_FILE` grup veya başkası okuyorsa (örneğin `0644`) süreç anahtarı kabul etmez. `ApivomSettings` temsili anahtarı yazdırmaz.

`CLM_OKUYUCU` doğrulama yazamaz. `CLM_DOGRULAYICI` ayrı dosyadır. İki dosyada aynı belirteç varsa süreç açılmaz. Eksik kart veya gerekçe `422` ve `BICIM` döner.

`POST /api/v1/taraf/{party_id}/dogrulama` ana kartın dört göz yolu değildir. Kanıt ekler, altın kaydı değiştirmez. Sapma ayrı dört göz görevi açar.

## Şema

`0022_apivom` ve `0023_clm_dogrulama` göçün içinde `mdorm_app` için `GRANT` ve `REVOKE` taşır. Yeni tablolarda `no_delete` ve `no_truncate` tetiği vardır. `apivom_evidence` ve `apivom_gazette` salt eklenir: `UPDATE` yoktur, güncelleme tetikle de reddedilir. CLM sözleşmesi ekleme anında yazılır.

## Bu konaktaki test

Linux, PostgreSQL 16, pwsh PATH'te. Tek kullanımlık göç veritabanı `mdorm_goc_079`. Tam `pytest tests` çıkış 0: 328 geçti, 0 kaldı, 0 hata, 1 atlandı, 329 toplandı. Atlama: `tests/test_rabbit_lab.py` RabbitMQ adresi yok. Atlama geçti sayılmaz. Göç testleri atlanmadı.

## Bilinçli bırakılanlar

Hız ve günlük sayaç bellek içindedir. MDORM'un kendi önbelleği yoktur; ücretsiz önbellek Apivom yanıtındaki `cached` alanıdır. JSON Schema kütüphanesi kilit dosyasına eklenmedi. `Invoke-MdrmNative` varsayılan 600 saniye uzun `pg_dump` için ayrıca izlenir. Önceki `Kur` çıkış kodu, `Goc` `ON_ERROR_STOP` ve `SHA256.Create` kalıntıları bu dilimin dışında kaldı.
