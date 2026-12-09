# MDORM 0.1.71.dev0 değişiklik notu

0.1.70 Windows provası kaldı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Tam `Yukselt -IzoleProva` API'yi kaldırmıyordu: `Baslat` yerinde yüküne her zaman `port=8741` yazıyor, `app_runtime_env` izole 18872 için kapanıyor ve manifesto geri alınıyordu. Port kaynağı artık manifestodaki porttur. Canlıda 8741 durur. İzolede manifesto, `app-env` ve `Baslat` aynı izole portu taşır; 8741 bu yola yazılmaz ve izole 8741 reddi sürer. Başarılı yükseltmede `yerinde_yukseltme` kalır. Ağ kaydı açıksa API HTTPS dinler.

`Ilk-Yonetici` çıkış kodunu «yazılmadı» diye gizliyordu. Parola dosyası varken üzerine yazılmaz. Hesap varsa dosya durur ve parola basılmaz. Hesap yoksa dosyadaki parola ile hesap oluşur. Veritabanı yoksa bağlantı dizesi basılmadan durulur. Manifest portu yoksa 8741 varsayılmaz.

`test_yapilandirma_fail_closed` Windows'ta kalkmadı çünkü aynı PowerShell süreci `MDORM_AUTH_LOCAL=1` bırakmıştı. Ürün kuralı değişmedi: DEV ve yerel kimlik, OIDC olmadan açılır. Test artık `MDORM_` değişkenlerini temizler; sentetik kimlik de yerel kimlik de kapalıyken yapılandırma yine kalkar. Sahte geçiş yoktur.

PATH üzerindeki göreli klasörler atlanır. `./tool` ve `.\psql.exe` reddedilir.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 287 geçti, 0 kaldı, 4 atlandı, 291 toplandı. Atlananlar RabbitMQ laboratuvarı ve PATH üzerinde `pwsh` arayan eski betik testleridir. pwsh 7.4.6 ile 8 test gerçekten koştu. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
