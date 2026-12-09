# 0.1.7 ölçüm

Kabul tutanağı değildir. Üretim SLA’sı değildir. Hedef makine ölçülmedi.

## Karar

Ortam: bu bulut sanal makinesi, PostgreSQL 16.15, 8 Kasım 2026. Süre 60 saniye, ısınma 2 saniye, eşzamanlı istemci 8. Uç `POST /v1/decide`. Kural `FATURA-ONAY-SENTETIK`, 3 satır, vuruş FIRST. Eşikler `lab/sentetik-fatura.json` içindeki örnek parametrelerdir (80 ve 250). Üretim kataloğu değildir. Yazarı `POZ-KURAL-YAZAR-01`, onaylayanı `POZ-KURAL-ONAY-01`.

Çağrı 14437. HTTP 200: 13587. HTTP 422: 850. Bu 422’ler kasıtlı eksik gövdedir, çökme değildir. Sonuçlar: TEMIZ 3398, UYARI 3396, UST_YETKI 3398, BILGI_EKSIK 3395.

p50 33,83 ms. p95 40,16 ms. p99 45,88 ms. Hız 14437 çağrı/dk.

Tasarım paketi §5.4: p95 ≤ 300 ms ve ≥ 10.000 çağrı/dk. Bu ölçümde ikisi de PASS. Tek kural, gölge kip, tek sanal makine. Dolu kural kütüphanesi ve üretim değildir.

İz satırı `transaction_ref` ile okunur. Aynı Idempotency-Key aynı `decision_id` döner.

## Bulanık arama

Küme 4000 sentetik unvan. `pg_trgm`. Eşik çağrıda 0,2. Sunucunun 0,3 varsayılanı kullanılmadı. Sorgu 60. p50 12,95 ms. p95 22,60 ms. p99 23,06 ms. Spec §11.3 ≤ 2 s: bu kümede PASS. API en çok 50 satır döndürür. Milyon satır ölçülmedi. Türkçe örnekler: İstanbul, Iğdır, Şırnak, izmir. Normalizasyon tr-TR büyük harf ve hukuki ek katlamasıdır.

## Camel

OpenJDK 21 bu sanal makinede zaten vardı. Hedefe kurulmadı. `lab/camel/LOCK` SHA-256 listesidir. Rota çalıştı: `CAMEL_SENTETIK_OK`. Windows Camel kapısı yapılmadı.

## Test

`pytest tests`: 76 geçti, 0 kaldı. 0.1.6 raporunda sayı yazılmamıştı. O oturumun son tam koşusu 72 testti.
