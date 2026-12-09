# MDORM 0.1.127.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0053_kart_yazi`. Head budur. 0.1.100, 0.1.125 ve 0.1.126 üzerinden `alembic upgrade head` bu göçe çıkar. 0001–0050 baytları değişmedi. `0051_down.sql` bağ işlevini 0050 haline getirir; özet `tests/fixtures/goc-sha-0.1.127.sha256`.

O-125-1 ve O-125-2 durur. `test_acl_yukari_asagi_yukari` baştan `0050_kart_ad` inişine ve yeniden başa ACL metnini eşit bekler. `test_goc_0038_ve_0032_fark_sifir` maskesiz durur.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| Kart ekleme | Uygulama rolü onaylı kart ekleyemez. `party_a`, `party_b`, karşı taraf, aktivasyon, onaylayan, durum ve kapı sütunlarını değiştiremez. Sahte ekleme ve ardından BAĞLA ile FATURA reddedilir. |
| Aday bağlama | `mdorm_kart_aday_bagla` yalnız sonucu `YENI` olan ve `mdorm_id` eşleşen adayı yazar. Uygulama rolünün doğrudan çağrısı reddedilir. Gerçek adayın YENİ onayı aktif olur ve fatura uygun olur. |
| Kredi eşiği | `POST /v1/change-requests` geçerli ondalığı kabul eder. `NaN` ve sayı olmayan değer `422` döner. Alan gövdede yoksa kayıtlı değer durur. `GET /v1/parties/{id}` değeri gösterir. |
| YENİ çakışması | Aday bağlama hatası `409 AKTIVASYON` döner. |
| OIDC | `exp` olmayan imzalı belirteç reddedilir. DEV dışı yapılandırma metni istemci sırrını zorunlu saymaz. |
| Kullanıcı | Bilinmeyen kullanıcıyı kapatmak `404 KAYIT_YOK` döner. |
| İniş | `0051_down` `mdorm_sozlesme_bagla` gövdesini üç sütunlu çakışmaya geri alır, sonra `altin_sozlesme_tek_bag` indeksini düşer. `mdorm_acl_kopya` yoksa `0053` mevcut haklardan oluşturur. 0.1.125'te uygulanmış göçün eski NULL `proacl` değeri geri gelmez; haklar kapalı kalır. |

## İz

`MDM-F-004` API testi ile davranış testine geçti. `MDM-N-007` yapılmadı olarak durur; arama ölçümü bir uçtan çağrılmaz. Dış kapı modülü matris kanıtı değildir. Kabul iddiası yoktur.

## Beklenti

Test beklentisi gevşetilmedi. Kurulum ekleri sahip rolüyle yazılır. Kilidi kanıtlayan testler uygulama rolü ve API üzerinden yürür.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_ALLOW_SYNTHETIC_OIDC`, `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_EXTERNAL_LIVE_CALLS`, `MDORM_LOGO_WRITE_ENABLED`.

## Bu konaktaki test

PostgreSQL 16. Açılan zip. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 520 geçti, 0 kaldı, 0 hata, 1 atlandı, 521 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Kapalı kalanlar

Alan kartı, canlı Logo/ERP ve 59b, GS1 öneki, kategori ağacı, UN listesi, 12b JVO, tam DMN, güven parametresi, SLA, e-fatura listesi, saklama süresi, 42c türleri, A/B/T hüküm derlemesi, WP-06 metni, RabbitMQ, CRM, WP-08 bağlayıcıları, İK senkronu, canlı SIEM, 12 ay şema desteği, PROD kapasite kabulü ve PROD promosyonu dış karardır. MERNİS, MERSİS, KPS ve Apivom sözleşmesi yoktur. OIDC yetkilendirme kodu akışı yoktur.
