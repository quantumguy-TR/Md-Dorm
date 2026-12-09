# 0.1.20 Windows prova planı

0.1.19 incelemesi 136 testi geçirdi. O06 açık olduğu için Windows provası ilerletilmedi. Bu oturum Windows PowerShell çalıştırmadı. Aşağıdaki adımlar geçti sayılamaz. 0.1.11 provası bu kapının kanıtı değildir. Canlı yükseltme onaylı değildir.

API, yaşam döngüsü, yol negatifleri ve geri alma kapıları duruyor. Dolu runtime kökünde `Kur-MDORM.ps1 -Apply` yeniden çalıştırılmaz. PgRoot dosyası ve `mdorm_dev` ACL'i bu paketle yazılmaz.

## Yerleşim

| Rol | Yol |
| --- | --- |
| PG kökü | `C:\Operator\MDORM-DEV` |
| Runtime | `C:\Operator\MDORM-STAGE\MDORM-DEV` |
| Kopya | `mdorm_restore_w117` |

## Koşulacaklar

1. Yeni SHA-256 doğrulanır. Kod yalnız runtime köküne konur.
2. `Goc-MDORM.ps1 -Mod klon -Database mdorm_restore_w117 -RuntimeRoot <runtime> -PgRoot <PG>` grant dosyasını yalnız bu ada açar. `mdorm_grant_database` bu addır.
3. Dosya `mdorm_dev`, başka kopya, eksik değişken, sorgu dizesi veya eksik tam adla çalıştırılırsa sıfırdan farklı çıkar ve hiçbir ACL değişmez.
4. Gerçek `mdorm_app` kopyada `party` okur. `TEMP`, DDL ve tanık `EXECUTE` reddedilir. Sahip bağlantısı bu kanıtın yerine geçmez.
5. API, API-only durdurma, yol negatifleri ve runtime geri alma ayrı koşulur. 8741, 55432, 8000, 8800 ve `-LegacyTransition` yoktur.
