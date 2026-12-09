# MDORM 0.1.128.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0055_sentetik_temizle`. Head budur. 0.1.100, 0.1.120, 0.1.125 ve 0.1.126 üzerinden `alembic upgrade head` bu göçe çıkar. 0001–0050 baytları değişmedi. `0053_up.sql` ACL kopyasının sahibini `mdorm_owner` yapar. Özet `tests/fixtures/goc-sha-0.1.128.sha256`.

0.1.126 kilitleri durur: sahte onaylı kart eklenemez ve güncellenemez, `mdorm_kart_aday_bagla` yalnız `YENI` eşleşmesini yazar, kredi eşiğinde `NaN` `422` döner ve alan gövdede yoksa kayıtlı değer durur.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-127-1 | Uygulama rolünün eklediği taslakta `gate1` ve `gate2` `BEKLIYOR` olmak zorundadır. `aktivasyon_party_id` ve `aktivasyon_aday_id` boştur. `requested_by` açık biletin aktörüdür. `mdorm_kart_kapi('KAPI2')` onaylı ve taslak olmayan kart ister. `POST /v1/contracts/{id}/gates/KAPI2` onaysız kartta `409 DORT_GOZ` döner; yürürlük olayı yazılmaz. Tek onay, hukuk kapısı olmadan yürürlüğe geçmez. |
| B-127-2 | `0053` ve `0054`, `mdorm_acl_kopya` tablosunu `mdorm_owner` sahibine verir. 0.1.125 şekli (0051 uygulanmış, tablo yok) süper kullanıcıyla başa çıkarılır; ardından `02_grant_app.sql` yerinde kipte sahip rolüyle çıkış 0 verir. |
| Kredi aralığı | `1e140000` ve `1e-140000` `POST /v1/change-requests` üzerinde `422 BICIM` döner. |
| N-2 | Uygulama rolü `requested_by`, `requested_by_position`, `code`, `type_code` ve `valid_to` sütunlarını güncelleyemez. İstekteki `requested_by` bilet aktörüne bağlıdır. |
| N-3 | Taslak eklemede aktivasyon sütunları boştur. Önceden yazılmış kimlik bir adayı kilitleyemez. |
| N-4 | `0051_down` `mdorm_olay_durum` ve `mdorm_olay_koy` gövdelerini 0051 halinde bırakır. Bu not bunu değiştirmez. |
| N-5 | `party.kredi_esik`, `segment`, `status` ve `title_raw` üzerindeki uygulama rolü yetkisi 0.1.126 ile aynıdır. Karar bu sütunları kullanmaz. |
| Sentetik yük | `mdorm sentetik yukle` on üç alanın her öğesine beş satır yazar. Kimlik `SENTETIK-TCKN`, `SENTETIK-VKN` veya `SENTETIK-MERSIS` biçimindedir; gerçek numara üretilmez. Ad `SENTETİK` ile başlar. İkinci çalıştırma çoğaltmaz. `PROD` reddedilir. Kutu olayı yazılabilir; `published_at` boş kalır. Yayın yapılmaz. |
| Sentetik temizleme | `mdorm sentetik temizle` sayar, silmez. `--onayla` yalnız işaretli satırı siler. Bayrak yokken ve işaretsiz satırda silme koruması durur. Talep, denetim ve sürüm satırları durur. |

## İniş sınırı

`0051_down` `mdorm_sozlesme_bagla` gövdesini üç sütunlu çakışmaya geri alır, sonra `altin_sozlesme_tek_bag` indeksini düşer. `mdorm_acl_kopya` yoksa sonraki göç mevcut haklardan oluşturur. 0.1.125'te uygulanmış göçün eski NULL `proacl` değeri geri gelmez; haklar kapalı kalır.

## Sentetik veri

Bu yük gerçek içe aktarma değildir. Matris bunu kanıt saymaz. `MDM-N-007` yapılmadı olarak durur. Dış kapı modülü matris kanıtı değildir.

Komutlar, yükseltilmemiş PowerShell 5.1 ile `C:\MDORM-DEV` altında:

```powershell
cd C:\MDORM-DEV
.\.venv\Scripts\python.exe -m mdorm sentetik yukle --kuru
.\.venv\Scripts\python.exe -m mdorm sentetik yukle
.\.venv\Scripts\python.exe -m mdorm sentetik temizle
.\.venv\Scripts\python.exe -m mdorm sentetik temizle --onayla
```

`--kuru` alan ve öğe sayılarını yazar, tabloya dokunmaz. Temizleme sahip bağlantısı (`MDORM_DATABASE_URL_OWNER`) ister. Ortam `PROD` ise komut çıkış 3 verir.

Girişten sonra okuma yolu `/anaveri`. Alan, öğe, arama ve kayıt sayfaları buradadır. Oturum yoksa `/giris` yoluna döner. Kişi kimliği, IBAN ile aynı maskeyi kullanır.

## İz

Matris sayıları değişmedi. Kabul iddiası yoktur.

## Beklenti

Test beklentisi gevşetilmedi. Kurulum ekleri sahip rolüyle yazılır. Kilidi kanıtlayan testler uygulama rolü ve API üzerinden yürür.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_ALLOW_SYNTHETIC_OIDC`, `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_EXTERNAL_LIVE_CALLS`, `MDORM_LOGO_WRITE_ENABLED`.

## Bu konaktaki test

PostgreSQL 16. Açılan zip. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 526 geçti, 0 kaldı, 0 hata, 1 atlandı, 527 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Kapalı kalanlar

Alan kartı, canlı Logo/ERP ve 59b, GS1 öneki, kategori ağacı, UN listesi, 12b JVO, tam DMN, güven parametresi, SLA, e-fatura listesi, saklama süresi, 42c türleri, A/B/T hüküm derlemesi, WP-06 metni, RabbitMQ, CRM, WP-08 bağlayıcıları, İK senkronu, canlı SIEM, 12 ay şema desteği, PROD kapasite kabulü ve PROD promosyonu dış karardır. MERNİS, MERSİS, KPS ve Apivom sözleşmesi yoktur. OIDC yetkilendirme kodu akışı yoktur.
