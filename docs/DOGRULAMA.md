# MDORM 0.1.27 doğrulama

0.1.28 ölçümü `docs/DEGISIKLIK-0.1.28.md` içindedir. Bu dosyadaki sayılar 0.1.27 içindir.

Kabul tutanağı değildir. 0.1.26 Windows provasında 8 yol negatifi, 7 veritabanı ve grant negatifi ve tek kullanımlık kaplama geri alma turu geçti. Bu tam kabul değildir. Aynı provada normal başlangıç 18726 üzerinde açıldı, durdurma manifestteki 18717 yüzünden reddetti. Aday kapatılmadı.

Bu oturum hedefe bağlanmadı. Windows PowerShell 5.1 çalıştırılmadı. Bu konakta PowerShell 7.5.4, authored başlangıç kaydı ve durdurma tanığı zincirini `py -3.12 -P` üzerinden çalıştırdı. 5.1 bu port sözleşmesinin kanıtı değildir.

Bu konakta `pytest tests`: 145 geçti, 0 kaldı, 0 atlandı. PostgreSQL 16 ICU tr-TR, `mdorm_test`. Kayıtsız 18717 manifesti 18726 dinleyiciyi durdurmaz. Başlangıç kaydı veya açık tanıkla durur. 8000, 8741, 55432 ve yabancı dinleyici boş küme bırakır.

Kurulum manifesti bu açılışta yeniden yazılmaz. API-only PostgreSQL ve legacy varsayılanı durur. A-09 imha kapalıdır. Canlı yükseltme onaylı değildir.

## Paket

Zip özeti bu dosyanın arşiv kopyasında yoktur. Yetkili özet yan dosyadır.
