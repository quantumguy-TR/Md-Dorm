# Öz inceleme

Tarih: 2026-11-08. İnceleyen: bu geliştirme oturumunun yazarı. Bağımsız inceleme yapılmamıştır ve açıktır. Sızma testi yapılmamıştır. “KRİTİK bulgu yok” ifadesi kabul kararı değildir.

## KRİTİK

Bu öz incelemede, dört gözü delen veya Function düğümünü çalıştıran bir kod yolu bırakılmadı. Function düğümü zen-engine’e gitmeden reddedilir. Bu, bağımsız teyit değildir.

## YÜKSEK

1. Bağımsız kod incelemesi ve canlı öncesi sızma testi yok. Süreç maddesi açık.
2. Sentetik OIDC parola doğrulamaz. Yalnız `MDORM_ENV=DEV`, `MDORM_ALLOW_SYNTHETIC_OIDC=1` ve geri döngü adresi birlikteyken açılır. Varsayılan kapalıdır. Yine de bu, kurumsal kimlik sağlayıcısı değildir.
3. Tablo sahibi, tetiği kapatarak denetim satırını değiştirebilir. Uygulama rolü UPDATE ve DELETE alamaz; test bunu ölçer. Sahip kimliğinin süreli ve kayıtlı kullanımı bu pakette yok.
4. TLS uygulama sürecinde sonlanmaz. DEV geri döngüde HTTP kullanılır. DEV dışı açılış https OIDC ve `sslmode=require` olmadan reddedilir. Bu oturumda böyle bir açılış yoktur.
5. Yük (p95, 10.000 çağrı/dk), kapsamlı yetki sızma testi ve canlı Logo/Nexus entegrasyon testi ölçülmedi. Geçmiş sayılmaz.

## ORTA

1. Zincir başı sunucu dışına yazılmıyor. Günlük dış kopya görevi kurulmadı; ortak görev zamanlayıcısına dokunulmadı.
2. Kalite skoru, mükerrer eşik, grup VKN listesi, YK-09 ve YK-10 değerleri yok. İlgili uçlar fail-closed.
3. 12 aylık Logo simülasyonu yok. Yayın durumu `YAYINDA_DEV_SENTETIK`. Kesin kip açılamaz.
4. Idempotency kaydı yanıt gövdesini tutar. Sentetik DEV dışında kişisel veri taşımamak için saklama işi ayrıca yazılmalıdır.
5. Authlib 1.9 `authlib.jose` için emeklilik uyarısı verir. Doğrulama bu API ile yapılır; 2.0 öncesi uyumluluk notu sürücüdedir.
6. KEO, Camel ve RabbitMQ çalıştırılmaz. Outbox dosya simülasyonuna yazılabilir. Canlı yayıncı kapalıdır.

## DÜŞÜK

1. MERSİS için yalnız 16 hane biçimi vardır. Kontrol basamağı belgede yoktur.
2. Test istemcisi Starlette sürüm uyarısı verir. Üretim yolu değildir.
3. Ürün, organizasyon, sözleşme, DMN ve gece kalite taraması bu dilimde yoktur.

## Regresyon

Pytest paketi sentetik `mdorm_test` veritabanında çalıştırıldı. Göç `mdorm_migrate` üzerinde `upgrade`, `downgrade base`, `upgrade` ile geri alındı. Ayrıntı test çıktısındadır.
