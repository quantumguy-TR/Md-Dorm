# MDORM 0.1.135.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Nexus'a ve Logo'ya yazma yoktur. Yeni göç `0062_nexus_parti`. Head budur. 0001–0061 baytları 0.1.134 ile aynıdır.

Yükseltmeden önce süper kullanıcı ile bir kez `deploy/sql/03_yukleyici_rol.sql` uygulanmış olmalıdır. Rol `NOLOGIN`'dir.

0.1.132 bayraklarında satır doğum kimliği yoktur. O paketten gelen bir veritabanında yükseltmeden önce `temizle --onayla` çalıştırılır. `alembic downgrade 0056_sentetik_bayrak` INSERT yetkisini geri verir; o revizyonda temizlik çalıştırılmaz.

## Nexus hazırlığı

Kaynak klasör salt okunur açılır. Kolon başlıkları bir eşleme dosyasıyla MDORM alanına bağlanır. Şablon `docs/ornek/nexus-esleme.json`. Tanınmayan kolon yüklenmez. Ham VKN, TCKN, MERSİS, IBAN, telefon, e-posta ve kişi adı veritabanına girmez. Sağlama hanesi maskeden önce hesaplanır; yalnız geçerli veya geçersiz saklanır. Belirteç HMAC-SHA256'tır. Anahtar `secrets/nexus-maske.key` dosyasındadır, basılmaz. Görünen biçim `MASKE-` önekidir. Tüzel unvan da varsayılan olarak maskelenir.

Aday `aday` veya `dogrulanmamis_aday` olarak iner. `aktif` inmez. İnceleme kuyruğu `inceleme_bekliyor` kalır. Birleştirme mevcut dört göz onayındadır; açan onaylayamaz.

`mdorm_dev` kabul edilir. Veritabanı adı `postgres` veya `PROD`, ve `MDORM_ENV=PROD`, reddedilir. Düz HTTP açılmaz. Sahneleme dumanı `mdorm_dev` adını reddetmeye devam eder.

## Komutlar

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem basliklar -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem kuru -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik -Esleme C:\MDORM-DEV\docs\ornek\nexus-esleme.json
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik -Esleme C:\MDORM-DEV\docs\ornek\nexus-esleme.json
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem geri-al -Parti PARTI_ID
```

Başlık komutu yalnız dosya adı, satır sayısı ve kolon başlığı basar. `--kuru` yazmaz. `geri-al` yalnız o partinin kendi doğum damgası tutan satırlarını siler. Sentetik ve elle girilmiş parti dışı satıra dokunmaz.

Maske anahtarı en az 32 bayttır ve kurulumun `secrets` klasörüne konur. Betik yükseltilmemiş oturumda çalışır. Yazma kökü `C:\MDORM-DEV` altıdır.

## Geri alma

`alembic downgrade 0061_sentetik_ebeveyn` Nexus tablolarını kaldırır. 0061 şeması durur.

Yerinde prova, son 24 saatte alınmış yedeği ister.

## Bu konaktaki test

PostgreSQL 16. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 561 geçti, 0 kaldı, 0 hata, 1 atlandı, 562 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

Yeni sınamalar `tests/test_nexus_135.py` içindedir: `test_baslik_deger_basmaz_ve_bilinmeyen_kolon_reddeder`, `test_kuru_yazmaz_ve_maske_sizmaz`, `test_geri_al_takas_gercek_satiri_birakir`, `test_dort_goz_olmadan_birlesmez`, `test_nexus_ve_logo_yazma_yolu_yok`, `test_inis_0061_nexus_tablosunu_kaldirir`.

`tests/e2e` içinde 20 test vardır.

## Kapalı kalanlar

Alan kartı, canlı Logo/ERP, Nexus API, MERNİS, MERSİS, KPS ve Apivom sözleşmesi yoktur. PROD kapasite kabulü dış karardır.
