# MDORM 0.1.96.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.95 durur. Head `0028_kural_karar` durur. Yeni göç dosyası yoktur.

- `Prova-Yerinde.ps1` klon göçünü kurulu eski kodla değil yeni paketin `alembic.ini` dosyası ve `PYTHONPATH` değeriyle koşar. `yerinde-prova.json` yalnız klonun `alembic_version` değeri paket head'ine eşitse yazılır. Dosyada klonun gerçek Alembic sürümü, paket SHA-256 özeti ve kullanılan yedeğin dosya adı, SHA-256 değeri ve dosya zamanı vardır.
- 24 saat kuralı yedeğin zamanını ölçer. 24 saatten eski yedekle prova reddedilir. `-Tamamla` tek başına prova yazamaz.
- `Yukselt-Canli` prova dosyasındaki paket özeti ve head bu paketle uyuşmazsa başlamaz.
- `test_mukerrer_acik_oneri_gocu_0027_de_kalir` kendi PG16 kümesini kurar. Önceki göç veritabanına dayanmaz. Mükerrer açık öneri göçü `0027_nexus_dikey` üzerinde durdurur.
- Genel `KeyError` işleyicisi yoktur. `422` ve `BICIM` yalnız şu sekiz uçta açık doğrulamayla üretilir: `POST /v1/anaveri/kritik-tarihler`, `POST /v1/anaveri/teminat-baglari`, `POST /v1/customer-packs`, `POST /v1/legal-holds`, `POST /v1/merges`, `POST /v1/org-units`, `POST /v1/org-units/succession`, `POST /v1/products/{product_id}/categories`.
- `Prova-Yerinde.ps1` ve `Yukselt-Canli.ps1` UTF-8 BOM ile yazılır.
- Port 8741 durdurma sonrası doluysa çıkış 1'dir. Mesaj kurulu sürümü yazar. Yükseltme başlamaz.
