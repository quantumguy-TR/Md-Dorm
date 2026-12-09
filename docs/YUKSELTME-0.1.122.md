# MDORM 0.1.122.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. 0001–0047 göç baytları değişmedi. Yeni göç `0048_zarf_kilit`. Head budur.

0.1.121 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## O-121

| Madde | Sonuç |
| --- | --- |
| O-121-1 | Ayrıcalıklı rol (`veri_yonetimi`, `kvkk`, `onaylayici`) gövdede parola kabul etmez. Parola sıfırlama ve sonradan rol yükseltme zarfa gider. Açan veya sıfırlayan parola metnini alamaz. Teslim alan Veri Yönetimi veya KVKK değilse `422` döner ve hesap ya da rol değişmez. |
| O-121-2 | `mdorm_app` `olay_kutu` güncelleyemez. `mdorm_olay_koy` aktör ve küçük harf tip listesi ister. `aktiflesti` bu listede yoktur. Giriş sayacı en çok 5 olur ve kilidi içeride 15 dakika tutar. |
| O-121-3 | Kart `aktivasyon_party_id` boşken tek tarafa kilitlenir. İkinci taraf `AKTIVASYON` alır. |
| O-121-4 | Süper kullanıcı göçünden sonra `mdorm_owner` tablo yetkisini alır. Alamazsa göç `kurulum durdu` ile biter. Parti yazımı `altin_yasam` iznini geçer. |
| O-121-5 | O-116-1…4 bu pakette kapanmadı. İlgili kod 0.1.116 ile aynıdır. Yeni bir kapanış kanıtı üretilmedi. `GeriYukle-Kopya.ps1` durur ve canlı `sir` yazmaz. |
| O-121-6 | Yerel oturum `oidc:` satırı açmaz. Onay yerel kimliği kullanır. Pasif yerel kimliği konu diye taşıyan belirteç onay veremez. |
| O-121-7 | 0040'a inince `party.approved_by` ve `approved_by_position` üzerinde `mdorm_app` UPDATE kalır. Bunu sevk edilmiş `0045_down.sql` yazar. Bu paket o dosyayı değiştirmez. |
| O-121-8 | `oidc-yerel-giris-yok` parolalı eski satırlar `yerel` olarak kalmaz. Kimlik `oidc:` önekine alınır. |
| O-121-9 | CLM `YENI` onayı yeni tarafı, ayrı bir `BAGLA` önerisi olmadan aktive eder. Başka tarafın kartı reddedilir. |

## Windows

Yeni PowerShell betiği yoktur. `chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur. Yerinde yükseltme `02_grant_app.sql` dosyasını yeniden uygular. Elle `GRANT` veya `REVOKE` yoktur.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 498 geçti, 0 kaldı, 0 hata, 1 atlandı, 499 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme kayıtlı bir zamanlanmış görev değildir. 0040'a inince `altin_yasam` DELETE biti ve `party.approved_by` sütun UPDATE'i sevk edilmiş 0045 inişinden kalır. Ayırma `party.status` değerini `AKTIF` yazabilir. Yaşam pasif kalır. O-116-1…4 kapanmadı. `GeriYukle-Kopya.ps1` kopya aracıdır.
