# MDORM 0.1.137.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Nexus'a ve Logo'ya yazma yoktur. Yeni göç yoktur. Head `0063_nexus_damga` durur. 0001–0063 baytları 0.1.136 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon, e-posta, kişi adı ve unvan veritabanına, loga, standart çıktıya ve `/anaveri` ekranına girmez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-136-1 | Kimlik taraması maskelemeden önceki ham metne bakar. `MASKE-` belirteci taranmaz. Reddedilen satır kodu yazılır; sağlam satırlar partiye girer ve `geri-al --parti` ile geri alınır. |
| B-136-2 | Kod ve referans sütunları belirteçlenir. Alt çizgi ve rakamlar arasındaki tek harf ayraç sayılır. Base64 ve onaltılık çözülüp taranır. Sütunlara bölünmüş numara ham kalmaz. |
| B-136-3 | Başlık komutu kimlik taşıyan dosya adını `dosya-N` olarak yazar. |

Maske anahtarı 32 bayttan kısa veya tekdüze ise reddedilir. Arap-Hint rakamları ASCII rakama katlanır; aynı VKN aynı belirteci verir. Çok uzun hücre iz bırakmadan çıkış 3 verir. Onaylanmış birleştirme görevi, partisi silinince `PARTI_SILINDI` olur. Dışa yazılan başlıkta `=`, `+`, `-` ve `@` ile başlayan hücre kaçırılır.

`mdorm_dev` kabul edilir. `postgres`, `PROD` ve `MDORM_ENV=PROD` reddedilir. Düz HTTP açılmaz.

## Komutlar

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem basliklar -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem kuru -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik -Esleme C:\MDORM-DEV\docs\ornek\nexus-esleme.json
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik -Esleme C:\MDORM-DEV\docs\ornek\nexus-esleme.json
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem geri-al -Parti PARTI_ID
```

Eşleme şablonu `docs/ornek/nexus-esleme.json`. Maske anahtarı `secrets/nexus-maske.key`.

## Geri alma

Şema 0.1.136 ile aynıdır. `alembic downgrade 0062_nexus_parti` damga düzeltmesini kaldırır. `0061` Nexus tablolarını kaldırır. `0056` inişinde temizlik çalıştırılmaz. Yerinde prova son 24 saatteki yedeği ister.

## Bu konaktaki test

PostgreSQL 16. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 572 geçti, 0 kaldı, 0 hata, 1 atlandı, 573 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

Yeni sınamalar: `test_b136_1_rastgele_anahtar_normal_satir_yuklenir`, `test_b136_2_bolunmus_kod_ham_kalmaz`, `test_b136_3_dosya_adi_basilmaz`, `test_buyuk_hucre_temiz_hata`, `test_unicode_rakam_ayni_belirtec`.

## Kapalı kalanlar

B-135-1, B-135-2, B-135-3, B-133-1, B-133-2, B-133-3, B-132-1 ve önceki engeller durur. Canlı Logo, Nexus API, MERNİS, MERSİS, KPS ve Apivom yoktur.
