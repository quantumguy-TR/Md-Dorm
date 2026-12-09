# Nexus entegrasyon isteği

Tarih: 23 Kasım 2026. Kaynak: Nexus ekibinin taslak cevabı. Bu liste Nexus'a bildirilir. Canlı çağrı yoktur. Üretim veya UAT iddiası değildir.

Nexus sürümü `1.15.1` dir. MDORM'dan Nexus'a giden okuma OAuth2 veya mTLS kullanmaz. Kimlik `X-Nexus-Key` başlığıdır. Sır ortam değişkeninde (`MDORM_NEXUS_KEY`) veya korumalı dosyada (`MDORM_NEXUS_KEY_FILE`) durur. URL'ye, günlük satırına ve hata metnine yazılmaz. `MDORM_EXTERNAL_LIVE_CALLS` kapalıdır. Port 8800 reddedilir. Zaman aşımı 3 saniyedir. Yalnız GET vardır.

## MDORM'un çağırdığı Nexus uçları

Öneksiz `/v1` yoktur.

| Yöntem | Uç |
| --- | --- |
| GET | `/health` |
| GET | `/api/decisions` |
| GET | `/api/decisions/{id}` |
| GET | `/api/rules/katalog` |
| GET | `/api/rules/actions` |
| GET | `/api/rules/dynamic` |

`{id}` `^[0-9a-f]{12}$` ile eşleşir. ULID beklenmez.

## MDORM'un açtığı uç

`POST /v1/rule-requests`. Rol `svc-nexus`. Kaynak `NEXUS_ONERI`. Talep dört göz onaya düşer. Yayın ve yazma `403` ve `NEXUS_YAZMA` döner. `Idempotency-Key` zorunludur. Aynı karar kimliği `409` ve `BRM18_002` döner. Aynı anahtar ve aynı gövde ilk yanıtı yineler. `kkdm_package_id` serbest metindir.

## Kip ve dikey

Gölge ve kesinti kipi Nexus'ta yoktur. Kip yönetimi yalnız MDORM kuralındadır. `ref_sector` 07 Lojistik, 09 Araç Kiralama ve 90 Merkez için `nexus_vertical` boştur. 09 notu `Muhasebe teyidi bekliyor` dur. Geçerli dikeyler: `kimya`, `otomotiv`, `arac_muayene`, `akaryakit`, `enerji`, `tarim`, `mermer`.

## İz

İstek ve yanıt `X-Correlation-Id` taşır. Denetim ayrıntısı `correlation_id` yazar. Karar paketi kimliği kural önerisinde `kkdm_package_id` alanındadır.
