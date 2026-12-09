# 0.1.21 Windows prova planı

0.1.20 grant ve gerçek `mdorm_app` okuması geçti. `PUBLIC` bağlantısı kapalı, `TEMP`, DDL ve tanık çağrısı reddedildi. API açılmadan durdurma betiği kapsam incelemesinde bırakıldı. Betik çalıştırılmadığı için ilgisiz komut satırı okunmadı.

Bu oturum Windows PowerShell çalıştırmadı. Aşağıdaki adımlar geçti sayılamaz. 0.1.11 provası bu kapının kanıtı değildir. Canlı yükseltme onaylı değildir. Kaynak operasyonda yama yapılmadı.

## Durum

| Konu | Durum |
| --- | --- |
| PG kökü | `C:\Operator\MDORM-DEV`; 90 dosya hash'i, sır baytları ve canlı kayıt hash'i prova sonunda aynı |
| Canlı | 0.1.3 HTTP 200, port 8000, 8741 ve PostgreSQL 55432 |
| Kopya | `mdorm_restore_w117`, `0008_zincir` |
| Runtime süreci | Yok |
| Koşulmayan | API, yaşam döngüsü, negatif, yol, geri alma |

## Koşulacaklar

1. Yeni SHA-256 doğrulanır. Kod yalnız runtime köküne konur. Dolu köke `Kur-MDORM.ps1 -Apply` yok.
2. `Durdur-MDORM.ps1` çağrılmadan önce sorgu metni genel envanterde `CommandLine` seçmemelidir. Komut satırı yalnız runtime aday PID'sindedir.
3. Runtime `.venv` ile seçilen boş portta API açılır ve API-only kapanır. 8741, 55432, 8000, 8800 ve `-LegacyTransition` yoktur. İkinci FILETIME uyuşmazsa kimse durmaz.
4. Yanlış manifest, PG `.venv`, PID 3884 ve ilgisiz 8000/8741 süreci için komut satırı okunmaz.
5. Yol negatifleri ve runtime geri alma ayrı koşulur. PgRoot dosyası yazılmaz.
