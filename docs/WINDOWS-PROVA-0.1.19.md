# 0.1.19 Windows prova planı

0.1.18 provası runtime-only güncellemeyi, değişmeyen kaynak URI ile `mdorm_restore_w117` head göçünü ve 13 audit / 6 trace hash eşitliğini geçirdi. Ardından gerçek `mdorm_app` bu kopyaya `CONNECT` alamadı. API, durdurma, yol negatifleri ve geri alma koşulmadı. Yeni runtime süreci yok. Canlı 0.1.3 HTTP 200, port 8000, 8741 ve PostgreSQL 55432 korundu. PgRoot 90 dosya hash'i aynı kaldı.

Bu oturum Windows PowerShell çalıştırmadı. Aşağıdaki yeniden koşu geçti sayılamaz. 0.1.11 provası bu kapının kanıtı değildir. Canlı yükseltme onaylı değildir. Dolu runtime kökünde `Kur-MDORM.ps1 -Apply` yeniden çalıştırılmaz.

## Yerleşim

| Rol | Yol | Durum |
| --- | --- | --- |
| PG kökü | `C:\Operator\MDORM-DEV` | Sır dosyası ve `mdorm_dev` ACL'i yazılmaz. Sürüm `0003_etki` kalır. |
| Runtime | `C:\Operator\MDORM-STAGE\MDORM-DEV` | Yalnız yeni kod. `.venv`, yedek ve kopya korunur. |
| Kopya | `mdorm_restore_w117` | Head `0008_zincir`. Uygulama `CONNECT` bu paketten sonra yeniden denenir. |

## Yeniden koşulacak adımlar

1. Yeni paketin SHA-256 değeri doğrulanır. Kod yalnız runtime köküne, authored runtime güncellemesiyle konur.
2. `Goc-MDORM.ps1 -Mod klon -Database mdorm_restore_w117 -RuntimeRoot <runtime> -PgRoot <PG>` yeniden çalışır. Grant yalnız bu ada `GRANT CONNECT ON DATABASE mdorm_restore_w117 TO mdorm_app` yazar. `TEMP`, `PUBLIC` ve `mdorm_dev` bu ifadede yoktur.
3. Gerçek `mdorm_app` parolasıyla yalnız kopyaya bağlanılır ve bir iş tablosu okunur. Sahip bağlantısının başarısı bu adımın yerine geçmez. Uygulama DDL yazamamalı ve tanık işlevini çalıştıramamalıdır. `mdorm_dev` `datacl` değeri değişmemelidir.
4. Seçilen boş portta runtime `.venv` ile API açılıp kapanır. 8741, 55432, 8000 ve 8800 seçilmez. `-IncludePostgres` ve `-LegacyTransition` yoktur. Bootstrap ve sahip sırrı süreç ortamında yoktur.
5. Yol, URI, yanlış hedef ve tanık negatifleri DDL veya ACL yazmadan kapanır.
6. Kaplama geri alma yalnız runtime envanterindedir.

Bu listenin hiçbiri 0.1.19 için bu oturumda geçti işaretlenemez.
