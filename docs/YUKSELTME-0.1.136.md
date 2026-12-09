# MDORM 0.1.136.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Nexus'a ve Logo'ya yazma yoktur. Yeni göç `0063_nexus_damga`. Head budur. 0001–0061 baytları 0.1.134 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon, e-posta, kişi adı ve unvan veritabanına, loga, standart çıktıya ve `/anaveri` ekranına girmez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-135-1 | NFKC ve görünmez karakter temizliğinden sonra gömülü rakam, `TR` ile başlayan numara, e-posta ve telefon alt-dizesi satırı reddeder. JSONL nesne ve dizi değerleri yüklenmez. `logo_kart`, `malzeme_ad`, `hizmet_ad` ve `hesap_ad` belirteçlenir. |
| B-135-2 | `inceleme_neden` yalnız sayılı neden kodudur. Kaynak metni yazılmaz. `/anaveri` çıktısı aynı taramadan geçer. |
| B-135-3 | Başlık komutu kimlik benzeri veya başlıksız hücreyi `?` yerine uyarı ve sütun sayısı olarak yazar. |

Parti damgası `mdorm_dogum` ve parti kimliğidir. Dört gözden sonra `geri-al` partiyi siler. Birleştirme aktörü biletten okunur; `requested_by` uygulama rolünce değiştirilemez. Sağlama kimlik türü başına `saglamalar` alanındadır. VKN boşluk ve noktadan sonra tek belirteç olur. Kodlama okunamazsa içerik basılmadan hata verilir. Eşleme yolu kaynak klasörün dışına çıkamaz. `basliklar` ve `kuru` `yazildi` basmaz; başlık çıktısı iletilir.

`mdorm_dev` kabul edilir. `postgres`, `PROD` ve `MDORM_ENV=PROD` reddedilir. Düz HTTP açılmaz.

## Komutlar

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem basliklar -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem kuru -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik -Esleme C:\MDORM-DEV\docs\ornek\nexus-esleme.json
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik -Esleme C:\MDORM-DEV\docs\ornek\nexus-esleme.json
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem geri-al -Parti PARTI_ID
```

Eşleme şablonu `docs/ornek/nexus-esleme.json`. Maske anahtarı `secrets/nexus-maske.key`, en az 32 bayt.

## Geri alma

`alembic downgrade 0062_nexus_parti` damga düzeltmesini ve `saglamalar` sütununu kaldırır. `0061` Nexus tablolarını da kaldırır.

`0056` inişi INSERT yetkisini geri verir. O revizyonda temizlik çalıştırılmaz. Yerinde prova son 24 saatteki yedeği ister.

## Bu konaktaki test

PostgreSQL 16. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 567 geçti, 0 kaldı, 0 hata, 1 atlandı, 568 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

Yeni sınamalar: `test_b135_1_gomulu_deger_yuklenmez`, `test_b135_2_inceleme_metni_ekrana_girer`, `test_b135_3_basliksiz_deger_basmaz`, `test_normal_vkn_ayni_belirtec`, `test_esleme_yol_gecisi_reddeder`, `test_geri_al_onaydan_sonra_siler`.

## Kapalı kalanlar

B-133-1, B-133-2, B-133-3, B-132-1 ve önceki engeller durur. Canlı Logo, Nexus API, MERNİS, MERSİS, KPS ve Apivom yoktur.
