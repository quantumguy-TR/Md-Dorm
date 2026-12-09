# 0.1.18 Windows prova planı

0.1.17 paketinde stage, normal Windows venv, runtime yedeği ve `mdorm_restore_w117` pristine kopyası hedefte yapıldı. Authored `Goc-MDORM.ps1` tanık kurulmadan durdu. Kopya `0003_etki` kaldı. API, durdurma, negatifler ve geri alma koşulmadı. PgRoot'ta seçilen 90 dosya hash'i ve canlı kayıt hash'i aynı kaldı. 0.1.3 HTTP 200, port 8000, 8741 ve PostgreSQL 55432 korundu. Yeni runtime süreci yok.

Bu dosya 0.1.18 için yapılacak işi yazar. Bu oturum Windows PowerShell çalıştırmadı. Aşağıdaki yeniden koşu geçti sayılamaz. 0.1.11 provası bu kapının kanıtı değildir. Canlı yükseltme onaylı değildir. Dolu runtime kökünde `Kur-MDORM.ps1 -Apply` yeniden çalıştırılmaz.

## Yerleşim, değişmeden

| Rol | Yol | Bu yeniden koşuda |
| --- | --- | --- |
| PG kökü | `C:\Operator\MDORM-DEV` | Sır dosyası `mdorm_dev` URI'si ile kalır. Dosya yazılmaz. |
| Runtime | `C:\Operator\MDORM-STAGE\MDORM-DEV` | Yalnız yeni kod. Mevcut `.venv`, yedek ve kopya korunur. |
| Kopya | `mdorm_restore_w117` | Göçten önce hâlâ `0003_etki`. `mdorm_dev` DDL hedefi değildir. |
| Canlı API | `127.0.0.1:8741` | Dokunulmaz. |
| PostgreSQL | `127.0.0.1:55432` | Yeniden başlatılmaz. |

## Yeniden koşulacak adımlar

1. Yeni paketin SHA-256 değeri doğrulanır. Kod yalnız runtime köküne konur. PgRoot'a kopyalanmaz. `Kur-MDORM.ps1 -Apply` dolu köke tekrar çalışmaz.
2. `Goc-MDORM.ps1 -Mod klon -Database mdorm_restore_w117 -RuntimeRoot C:\Operator\MDORM-STAGE\MDORM-DEV -PgRoot C:\Operator\MDORM-DEV`  
   Kaynak URI bellekte yalnız kopya adına çevrilir. Sır dosyası değişmez. Tanık ve Alembic yalnız kopyadadır. `mdorm_dev` sürümü `0003_etki` kalır.
3. Aynı runtime `.venv` ile seçilen boş portta API açılır ve kapanır. Port 8741, 55432, 8000 ve 8800 seçilmez. `-IncludePostgres` ve `-LegacyTransition` yoktur.
4. Sorgu dizesi, yanlış veritabanı, yanlış port, yanlış dizin ve sahte tanık DDL'den önce kapanır.
5. Junction, 8.3, kardeş yol, `..`, aynı kök, iç içe kök ve çelişen ortam değişkeni yazmadan kapanır.
6. Kaplama ve geri alma yalnız runtime envanterindedir. PgRoot dosyaları değişmez.

Bu listenin hiçbiri 0.1.18 için bu oturumda geçti işaretlenemez.
