# MDORM 0.1.120.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. 0001–0045 göçünün yükseltme baytları değişmedi. `0045_down.sql` 0044 eşitleme işlevini, `yasam_parti_esle` tetiğini ve yazma yetkilerini geri koyar. Bunu sonraki göç yapamaz. Çünkü geri alma sırasında 0045'in kendi iniş betiği çalışır. Yeni göç `0046_kimlik_kilit`. Head budur.

0.1.119 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Kimlik

İstisna yayını ve KVKK dayanak onayı, oturumdaki kişinin `app_user` kaydını ister. Kayıt ürün açar.

- Yerel hesap `mdorm_kullanici_ac` ile yazılır. `veri_yonetimi` ve `kvkk` atanabilir rollerdir. BT yöneticisi `POST /v1/kullanicilar` ile verir.
- OIDC ve sentetik belirteç doğrulanınca `mdorm_kimlik_isle` konuyu, rolü ve pozisyonu yazar. Konu kimliğin kendisidir. Elle `app_user` eklenmez.
- Onaylayan, imzalı istekten gelen kişidir. Çağrıdaki onaycı parametresi yok sayılır. Öneren ile onaylayan ayrı kişidir.

## Aktiflik

`mdorm_sozlesme_bagla` ve `mdorm_yasam_gec` uydurma kaynak, onaycı veya sözleşme ile aktif yazmaz. Bağ, CLM onay kaydını (`altin_aday_karar`) ve imzalı onaylayanı ister. Aktiflik ayrıca `contract_card` satırını ister. Kart taslak değildir ve `approved_by` doludur. Sözleşme kartı yoksa altın aday onayı yaşamı yükseltmez. Bağ yine yazılır.

`mdorm_app` şunları yapamaz. Hepsi göç ve `deploy/sql/02_grant_app.sql` içindedir. BPCLM'de elle `GRANT` veya `REVOKE` yoktur. Yerinde yükseltme bu betiği yeniden uygular. İkinci uygulama aynı yetkide kalır. Elle adım yoktur.

- `app_user` ekleme
- `izleme_kvkk_dayanak` doğrudan yazma
- `approved_by` doğrudan güncelleme. Sütun `REVOKE` kalkmıştır. Koruma `party_onayci_kilit` tetiğidir. Meşru dört göz `mdorm_parti_onay_yaz` ile yazar.
- Sahte sözleşme, sahte onaycı veya sahte `clm_altin_onay` ile aktiflik

## Durum ve yaşam

`party.status` yaşamı `aktif` yapmaz. Askı ve pasif bu yazıyla yukarı çıkmaz. Ad değişikliği askı ve pasifte `status` alanını korur ve `approved_by` değerini yeniden yazar. Ayırma yolu `party.status` değerini `AKTIF` bırakabilir. Yaşam `pasif` kalır. Finans kapısı yaşamı okur. İki alan ayrıdır.

## Okuma

Hukuk ve `CLM_OKUYUCU` yaşamı, işlem kapısı kararını ve şirket kodu listesini okur. Vade, kredi limiti, ERP hesabı ve IBAN bu rollerde yoktur. Bu alanlar Veri Yönetimi, BT, veri platformu ve `FINANS` içindir.

`/v1/decide` çağıranı yaşamı okuyamazsa sonuç `KESIN_ENGEL` olur. HTTP hata dönmez.

## Sahip ve arama yolu

`SECURITY DEFINER` işlevleri `search_path = pg_catalog, public, pg_temp` kullanır. `pg_temp` sondadır. Tablo adları `public` şemasındadır. `mdorm_yasam_iz` uygulama rolüne açık değildir.

Göç `mdorm_yasam` rolünü açmaz. Rol 0.1.119'da açıldıysa ve artık sahip değilse düşer. Düşmezse göç hata verir. Sessiz yutma yoktur. Süper kullanıcı göçü çalıştırırsa işlevlerin sahibi `mdorm_owner` olur. `mdorm_owner` yoksa göç durur.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`.

## Windows

Yeni PowerShell betiği yoktur. `chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur. Kurulum göçü `0046_kimlik_kilit` uygular ve ardından `02_grant_app.sql` aynı kısıtı yazar. `mdorm_app` hesabına ekleme veya dayanak yazma yetkisi elle geri verilmez.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 483 geçti, 0 kaldı, 0 hata, 1 atlandı, 484 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme kayıtlı bir zamanlanmış görev değildir. Göç rolü `mdorm_owner` değilse ve süper kullanıcı da değilse sahip aktarımı hata verir. Ayırma `party.status` değerini `AKTIF` yazabilir. Yaşam pasif kalır.
