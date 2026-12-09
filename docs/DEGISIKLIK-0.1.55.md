# MDORM 0.1.55.dev0 değişiklik notu

Windows NTFS üzerinde sır dosyası izni. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Canlı komut sırası 0.1.54 ile aynıdır.

`chmod 0600` NTFS erişim listesini düşürmez. İlk yönetici parolası, kullanıcı parola dosyası ve sertifika anahtarı Python'dan yazılırken Windows ACL'i kurulur. Yedek anahtarı ve kurulum oturum sırrı `mdorm-dev.env` betikte `icacls` ile kapanır. Okuyabilenler yalnız sahip, SYSTEM `S-1-5-18` ve Administrators `S-1-5-32-544` olur. POSIX'te kip kontrolü durur. Testler atlanmaz.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 230 geçti, 0 kaldı, 4 atlandı. Toplam 234. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. 77/77 matrisi ve dört göz taraması geçti.
