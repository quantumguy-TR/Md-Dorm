# MDORM 0.1.138.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Nexus'a ve Logo'ya yazma yoktur. Yeni göç yoktur. Head `0063_nexus_damga` durur. 0001–0063 baytları 0.1.137 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon, e-posta, kişi adı ve unvan veritabanına, loga, standart çıktıya ve `/anaveri` ekranına girmez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-137-1 | Kod sütununda düz rakam uzunluğu reddetmez. Yalnız sağlama tutan VKN, TCKN veya IBAN işaretlenir. Komşu hücreler boşlukla birleştirilmez; sınır ayrı bakılır. |
| B-137-2 | `tur` yalnız `^[a-z_]{1,32}$` olur. `MASKE-` muafiyeti ham girdiye uygulanmaz; yalnız maskenin ürettiği belirteç ekranda durur. Base32, eksik dolgulu base64, yüzde kodu ve HTML varlık çözülür. |
| B-137-3 | PowerShell sarmalayıcı çıkış 3'te sayım, kod ve parti kimliğini geçirir ve `kısmi yazıldı, geri-al --parti <id>` yazar. |
| B-137-4 | Maske anahtarı onaltılık veya base64 metindir. Boşluk yalnız bu metinde düşer. 32 baytlık anahtarın son baytı `0x0a` olsa da kabul edilir. |
| B-138-1 | Yükseltilmiş oturumda sır dosyasının sahibi Administrators olabilir. Karar oturum SID'ine bakar. İzinli ACE oturum kullanıcısı, SYSTEM ve Administrators'tır. Başka SID ve devralınan ACE reddedilir. Yazarken sahip, oturum SID'ine alınır. |

Uzun kod ve `tur` hücresi 4096 karakteri aşarsa satır reddedilir. E-posta taraması geri izlemesizdir. Başlık komutu çözülmüş dosya adını basmaz. Onay kararı geri almada durur; görev durumu `PARTI_SILINDI` olur ve `audit_log` içine `NEXUS_PARTI_GERI` yazılır. Birleştirme isteği, onayı ve iadesi de `audit_log` satırı yazar. Başlık çıktısında `=`, `+`, `-` ve `@` ile başlayan hücre kaçırılır. Ayrı bir CSV dışa aktarma yoktur.

`mdorm_dev` kabul edilir. `postgres`, `PROD` ve `MDORM_ENV=PROD` reddedilir. Düz HTTP açılmaz.

## Biçim 1.0

Eşleme sürüm 1, `dosyalar.<dosya>.tur`, `ayirac` ve düz kolon hedefi olarak durur. Sürüm 2 aynı dosyada sütun rolü ekler: `belirtec`, `kod`, `metin`, `enum`, `tamsayi`, `ondalik`, `mantik`, `tarih`, `liste`, `yoksay`. Bilinmeyen hedef veya rol `Eşleme hedefi izin listesinde yok.` ile kapanır.

Şablon `docs/ornek/nexus-esleme-bicim1.json`. Sözlük `docs/ornek/bicim.json`. Bu sözlük brief'teki sütun adlarından kuruldu. SHA-256 `d1215670…` olan resmi Nexus `bicim.json` bu çalışma alanında yoktur. Gerçek paket sunucuda kalır. DEV ve sınama yalnız sentetik üreticiyi kullanır.

`paket.json` büyük sürüm ayrılırsa yükleme durur. Bayt, satır ve sha256 uyuşmazlığı yalnız dosya adıyla yazılır. Kayıt yoksa dosya yoktur; bu YOK değildir. Küçük sürüm artınca tanınmayan kolon sayılır ve atlanır.

`aday_anahtari`, `aday_a` ve `aday_b` aynı HMAC alanına (`aday_ref`) gider. `id_value` hem `party_aday` hem `party_ortak_numaralar` için `vkn` alanıdır. Satır belirteci türe ve `firma_no` + `logo_logicalref` çiftine bağlıdır. `*_aday` için zorunlu alan yalnız `aday_ref` dir. `kimlik_gecerli` 1 ise durum `aday`, değilse `dogrulanmamis_aday`. İnceleme satırı `inceleme_bekliyor` kalır ve yerleşik O(n²) kuyruk çalışmaz.

## Açık kararlar

D3 varsayılan: taraf olmayan ad ve kod açıktır. `MDORM_NEXUS_ACIK_AD=0` ise bunlar da belirteçlenir. D4 varsayılan: tüzel unvan kapalıdır (`MDORM_NEXUS_ACIK_UNVAN` yok). D5 varsayılan: aday, kayıt ve inceleme modeli açıktır. D7 açıktır: `doviz`, `odeme_plani`, `hesap_plani`, `proje`, `satis_elemani` ve `hizmet` eşlemede durur, `yoksay` ile yazılmaz, alan uydurulmaz.

Başlık çıktısında `=`, `+`, `-` ve `@` ile başlayan hücre kaçırılır. Ham hücre ayrı bir CSV dışa aktarmasına yazılmaz.

## Anahtar

`secrets/nexus-maske.key` ham bayt dosyası değildir. En az 32 baytın onaltılık yazımı (64 onaltılık karakter) veya base64 metnidir. Satır sonu, `CRLF` ve ara boşluk anahtarı değiştirmez. Çözülen bayt 32'den kısa veya 8 ayrı bayttan az ise reddedilir.

## Komutlar

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem basliklar -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem kuru -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik -Esleme C:\MDORM-DEV\docs\ornek\nexus-esleme.json
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle -Kaynak C:\Nexus\data\anaveri\mdorm_hazirlik -Esleme C:\MDORM-DEV\docs\ornek\nexus-esleme.json
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Nexus-Aktar-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem geri-al -Parti PARTI_ID
```

Eşleme şablonu `docs/ornek/nexus-esleme.json`.

## Geri alma

Şema 0.1.137 ile aynıdır. `alembic downgrade 0062_nexus_parti` damga düzeltmesini kaldırır. `0061` Nexus tablolarını kaldırır. `0056` inişinde temizlik çalıştırılmaz. Yerinde prova son 24 saatteki yedeği ister.

## Bu konaktaki test

PostgreSQL 16. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 589 geçti, 0 kaldı, 0 hata, 2 atlandı, 591 toplandı.

Atlamalar: `tests/test_rabbit_lab.py` ve `tests/test_dosya_acl.py::test_yukseltilmis_oturum_bilet_yazar` (Windows değil).

Yeni sınamalar: `test_b137_1_mevru_kod_yuklenir`, `test_b137_2_tur_ham_kalmaz`, `test_b137_2_maske_ham_girdi_taranir`, `test_b137_2_base64_dosya_adi_basilmaz`, `test_b137_3_kismi_yazildi_betige_duser`, `test_b137_kod_tavan_temiz`, `test_yonetici_sahip_kullanici_ace_kabul`, `test_yonetici_sahip_erisim_ozel_kalir`, `test_yukseltilmis_oturum_bilet_yazar`, `tests/test_nexus_bicim.py`.

## Kapalı kalanlar

B-137-1, B-137-2, B-137-3, B-137-4, B-136-1, B-136-2, B-136-3, B-135-1, B-135-2, B-135-3, B-133-1, B-133-2, B-133-3, B-132-1 ve önceki engeller durur. Canlı Logo, Nexus API, MERNİS, MERSİS, KPS ve Apivom yoktur.
