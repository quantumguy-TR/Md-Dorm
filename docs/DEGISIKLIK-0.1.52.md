# MDORM 0.1.52.dev0 değişiklik notu

Canlı 0.1.3 kurulumunun yerinde yükseltme yolu ve aynı pakette şirket ağından tarayıcı girişidir. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Göç `0018_hesap` yerel kullanıcı, oturum ve giriş denetimi tablolarını ekler. `DELETE` yoktur.

## Yerinde yükseltme

`Yukselt-Canli.ps1 -YerindeYukselt` sabit onay metni olmadan yazmaz. Kök, port ve veritabanı kurulum manifestosundan ve mevcut sır dosyasındaki veritabanı adından okunur. Sır yeniden üretilmez ve kopyalanmaz. Yalnız `urun=mdorm`, `ortam=DEV`, port `8741` ve veritabanı `mdorm_dev` olan kurulum kabul edilir.

Ön koşul: son 24 saatte alınmış `.dump.aes` yedeği ve bu yedeğin `mdorm_restore_*` kopyasında `0018_hesap` göçünün geçtiğini gösteren prova JSON'u. Özetler aynı olmalıdır.

Adımlar: yalnız kendi sürecini durdur, kod kaplaması, `Goc -Mod yerinde`, `02_grant_app.sql` kipi `yerinde`, aynı port ve aynı sırla başlat, `GET /v1/health`. Başarısızlıkta `GeriAl-Yerinde.ps1` önceki kodu ve yedekten `mdorm_dev` veritabanını geri alır.

`8741` ve `mdorm_dev` yalnız bu manifestoyu taşıyan kurulumda açılır. Manifesto yoksa eski ret durur.

## Yedek anahtarı

`MDORM_BACKUP_KEY` kurulum sırındadır. Betik, değeri yazdırmadan profil altında `MDORM-STAGE\secrets\backup.key` dosyasına koyar ve yalnız sahip okuma ACL'si verir. Geri yükleme önce kurulum sırına, yoksa bu dosyaya bakar.

## Ağ, kimlik ve HTTPS

Dinleme varsayılanı `127.0.0.1` dir. `-AgaAc` manifesto alanına bağlanır. Kimlik doğrulama veya HTTPS kapalıysa açılış reddedilir. `0.0.0.0` yalnız açık parametreyle yazılır.

Güvenlik duvarında yalnız `MDORM-8741-SirketAgi` vardır: gelen TCP 8741, uzak adres izinli CIDR listesi, profil Domain ve Private, program yolu MDORM. Geri alma yalnız bu kuralı siler.

Parolalar bcrypt ile durur. Oturum çerezi HttpOnly, Secure ve SameSite=Strict olur. Yazma istekleri CSRF belirteci ister. Beş başarısız giriş hesabı kilitler. Giriş, çıkış, başarısızlık ve kilit `login_audit` tablosuna yazılır. Roller yazar, onaylayıcı, iş okuma ve BT yöneticisidir. Dört göz kimliği giriş yapan kullanıcıdır. Ağ açıkken sentetik başlık kimliği kapalıdır.

İlk yönetici `Ilk-Yonetici.ps1` ile açılır. Parola ekrana ve günlüğe yazılmaz. HTTPS sertifikası profil altındadır. Entra sağlayıcı yeri boştur; çağrı yapmaz.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 222 geçti, 0 kaldı, 4 atlandı. Toplam 226. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. 77/77 matrisi ve dört göz taraması geçti.
