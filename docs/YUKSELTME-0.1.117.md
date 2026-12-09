# MDORM 0.1.117.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı, Apivom, KPS, MERSİS ve Nexus yazımı yoktur. Yayımlanmış göç baytları 0.1.108 ile aynıdır. Yeni göçler `0039_acl_saglik` sonrasındadır. Head `0043_olay_izleme`.

0.1.116 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Yeni göçler

- `0040_altin_yasam`: yaşam durumu, izinli geçiş tablosu, denetim izi. Mevcut taraflar `aktif` diye doldurulur.
- `0041_istisna_sirket`: istisna kuralı ve şirket kodu alt kaydı. Eşik satırı yoktur.
- `0042_steward_dogrulama`: Veri Yönetimi kuyruğu ve doğrulama isteği. Kimlik düz metin saklanmaz.
- `0043_olay_izleme`: CloudEvents kutusu, uç tablosu, izleme anlığı ve uyarı.

Eski `party.status` listesi durur. İlerleyen durum `altin_yasam` tablosundadır: `aday`, `dogrulanmamis_aday`, `aktif`, `askida`, `pasif`.

## Bayraklar

Hepsi varsayılan kapalıdır.

- `MDORM_OLAY_WEBHOOK_ACIK` varsayılan `false`. Açık değilken dağıtıcı göndermez.
- `MDORM_OLAY_IMZA_DOSYA` HMAC sırrının dosyasıdır. Dosyada `hmac=` satırı okunur. Dosya yoksa gönderim yoktur. Değer koda yazılmaz.
- `MDORM_DOGRULAMA_SAGLAYICI` varsayılan `kapali`. `noop` ve `sentetik` vardır. Canlı MERNİS, KPS, MERSİS veya GİB adresi yoktur.
- `MDORM_IZLEME_ACIK` varsayılan `false`. Kapalıyken iş `KAPALI` döner.
- `MDORM_IZLEME_TCKN` varsayılan `false`. Açılırsa yanıt `kvkk_dayanak` alanına `YASAL_DAYANAK_GEREKLI` yazar. Gerçek kişi izlemesi yasal dayanak olmadan koşmaz.

## Uçlar

Önek `/api/v1/taraf`. Yazma Veri Yönetimi rolündedir. Aktiflik yalnız mevcut altın aday dört göz onayından ve CLM sözleşme bağından gelir.

- `POST /aday` aday açar. Teklif kapısı açıktır. Cari kart, fatura ve ödeme `aktif` olmadan reddedilir.
- `GET|POST /{party_id}/yasam` durumu okur veya geçirir. `aktif` bu uçtan yazılmaz.
- `POST /{party_id}/islem-kapi` teklif ve ERP kapısını karar verir. Karar motoru `altin_party_id` ve `altin_islem` görünce aynı kuralı `KESIN_ENGEL` yazar.
- `POST /istisna` ve `POST /istisna/{kural_id}/onay` eşik verisini sürümler. Öneren onaylamaz. Varsayılan tutar yoktur.
- `POST|GET /{party_id}/sirket-kodu` şirket kodu, vade, limit, maskeli IBAN ve ERP hesap referansını tutar.
- `POST /kimlik-bagla` VKN veya TCKN ile mevcut Koyuncu Global ID'yi bulur. Numara dönmez.
- `POST /steward` ve `/{kayit_id}/sahiplen|birlestir|birlestir-onay|red|bol` belirsiz eşleşme kuyruğudur. Birleştirme dört göz ister.
- `POST /{party_id}/dogrulama-kuyruk` sağlayıcı kapalıysa kayıt `dogrulanmamis_aday` kalır.
- `POST /olay/dagit` ve `POST /izleme/kos` bayrak kapalıyken iş yapmaz.
- Komut: `mdorm ilerleme izleme` ve `mdorm ilerleme olay-dagit`. İkisi de varsayılan kapalıdır. Zamanlanmış görev yazılmaz.

Olay tipleri: `com.koyuncu.mdorm.taraf.aktiflesti`, `.guncellendi`, `.askiya_alindi`, `.izleme_uyarisi`. Gövde CloudEvents 1.0 JSON'dur. İmza `X-MDORM-Imza: sha256=...`. Taşıma arabirimi `OlayTasima`dır. Üretici RabbitMQ bilmez.

## Windows

Yeni PowerShell betiği yoktur. `chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur. HMAC dosyası da mevcut özel ACL denetiminden geçer. PowerShell 5.1'e `?.`, `??` veya üçlü operatör eklenmedi.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 471 geçti, 0 kaldı, 0 hata, 1 atlandı, 472 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme işi kayıtlı bir zamanlanmış görev değildir. Paketlenmiş `openapi.yaml` yeni yolları tek tek taşımaz; çalışan şema taşır. Bölme yeni aday açar, kimlik kopyalamaz.
