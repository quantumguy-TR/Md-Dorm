# MDORM 0.1.93.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0027_nexus_dikey` olur. Göç `ref_sector` satırlarını günceller ve dikey kısıtını ekler. Canlı Nexus çağrısı yoktur.

0.1.92 durur. Bu paket Nexus 1.15.1 cevabındaki okuma kimliği, dikey ve kural önerisi ucudur. Windows tekerlek deposu 0.1.91 ile aynıdır.

## Okuma

Kimlik `X-Nexus-Key` başlığıdır. Sır `MDORM_NEXUS_KEY` veya `MDORM_NEXUS_KEY_FILE` içindedir. URL'ye ve günlük satırına yazılmaz. OAuth2 ve mTLS yoktur. Zaman aşımı 3 saniyedir. Port 8800 reddedilir. `MDORM_EXTERNAL_LIVE_CALLS` kapalı kalır.

Kullanılan Nexus uçları, Nexus'a bildirilecek liste `docs/NEXUS-ENTEGRASYON-ISTEK.md` içindedir: `GET /health`, `GET /api/decisions`, `GET /api/decisions/{id}`, `GET /api/rules/katalog`, `GET /api/rules/actions`, `GET /api/rules/dynamic`.

## Karar kimliği ve dikey

Nexus karar kimliği `^[0-9a-f]{12}$` dir. `kkdm_package_id` serbest metindir. 07 Lojistik, 09 Araç Kiralama ve 90 Merkez için `nexus_vertical` boştur. 09 notu `Muhasebe teyidi bekliyor` dur. Gölge ve kesinti kipi Nexus'ta yoktur.

## Kural önerisi

`POST /v1/rule-requests` svc-nexus ile öneri açar, dört göze düşer ve yayınlamaz. `Idempotency-Key` zorunludur. Aynı karar kimliği `409` ve `BRM18_002` döner. İstek ve yanıt `X-Correlation-Id` taşır. Denetim ayrıntısı `correlation_id` yazar.

## Tekerlek

`deploy/wheelhouse` Python 3.12 `win_amd64` kümesidir. `tzdata` ve `colorama` depodadır. Özet `SHA256SUMS`. Linux tekerlekleri `deploy/wheelhouse-linux` altındadır.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, çıkış 0: 370 geçti, 0 kaldı, 0 hata, 1 atlandı, 371 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
