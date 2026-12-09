# MDORM 0.1.60.dev0 değişiklik notu

0.1.59 Windows provasının canlı geçişi kilitleyen hatalarının kapanışıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Kopya geri yükleme birleşik `C:\Operator\MDORM-DEV` kökünü kabul eder. Boş kapsam listesi sayı 0 ve kodlar `[]` ile geçerlidir; grant uygulanır. Yedek anahtarı `-AnahtarDosyasi` veya `MDORM-STAGE\secrets\backup.key` dosyasından okunur, kalıcı ortam değişkenine yazılmaz. Sertifika ve ilk yönetici dosyası atomik yazılır. Parola dosyası veritabanından önce yazılır; hata olursa hesap satırı geri alınır. FQDN `GetHostEntry` veya `Win32_ComputerSystem.Domain` ile okunur. Yerinde yükseltme önce resmi durdurma yapar, sonra 8741 kontrol edilir. `-Plan` yazmaz. `-Kurtar` yarım ad değişimini canlı ada döndürür.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 245 geçti, 0 kaldı, 4 atlandı, 249 toplandı. Atlananlar RabbitMQ laboratuvarı ve bu konakta PowerShell olmadığı için betik testleridir. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
