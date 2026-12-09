# MDORM 0.1.35.dev0 değişiklik notu

0.1.34 paketinin (`ec1d9bc36c7c0daa97a750e888b38689b06f1653f90024b728fee5f7fb276faf`) üzerine taşınabilir RabbitMQ laboratuvarı ekler. Bağımsız inceleme 0.1.34 için GEÇTİ dedi. Bu sürüm DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir.

## Ne değişti

`deploy/windows/RabbitLab-MDORM.ps1` PowerShell 5.1 betiğidir. İşlemler Kur, Baslat, Durdur ve Durum. Kur, sabitlenmiş `otp_win64_27.3.4.zip` ve `rabbitmq-server-windows-4.1.4.zip` dosyalarını yalnız seçilen kurulum kökünün `lab\rabbitmq` altına açar. Özetler `deploy/rabbitmq.sha256` içindedir. Uyuşmazlıkta veya dosya yoksa açılmaz. Ağdan indirme yoktur. MSI, Windows hizmeti, genel PATH, `ERLANG_HOME`, kayıt ve güvenlik duvarı değişmez. `ERLANG_HOME`, `RABBITMQ_BASE`, `RABBITMQ_CONFIG_FILE` ve çerez yalnız çocuk sürecin ortamına yazılır.

Dinleyici `127.0.0.1` ve boş bir porttur. 5672, 15672, 4369, 8000, 8741, 8800 ve 55432 seçilmez. Yönetim eklentisi kapalıdır. epmd ve dağıtım `127.0.0.1` üzerinde ve varsayılan olmayan portlardadır. Çerez ve `connection.env` laboratuvar klasöründedir. ACL yalnız geçerli kullanıcıya kalır. `guest` silinir. Her laboratuvarın kendi sanal konağı ve üretilmiş kullanıcısı vardır.

Durdurma kayıtlı PID, yürütülebilir yol ve kök eşleşmeden kimseyi seçmez. Bayat kayıt `stale-` klasörüne taşınır. Yeni damga yazılmaz. Başlatılmamış süreç sonlandırılmaz.

`pika==1.4.4` uygulama kilidine girdi. Tekerlek özeti `deploy/pika.sha256` ve `requirements-lab.lock` içindedir. Kurulum bunu pypdf gibi, kilit dosyasına tek `--hash` koymadan doğrular. Tek hash satırı pip’in `--require-hashes` kipini açıp kurulumu kırdığı için ana kilitte hash yoktur.

`test_rabbit_lab` adresi `MDORM_RABBIT_URL` veya `lab/rabbitmq/secrets/connection.env` dosyasından okur. İkisi de yoksa açık nedenle atlanır. Atlama geçti sayılmaz. Adres varken broker yoksa test kalır. Yayın, teslim, ölü mektup ve yeniden okuma turu durur.

Linux eşdeğeri `deploy/linux/rabbit-lab.sh`. Doğrulanmış generic-unix arşivini veya, bu makinede olduğu gibi, kurulu `rabbitmq-server` ikilisini laboratuvar klasöründe çalıştırır. Dağıtım sarmalayıcısı ve `/var/lib/rabbitmq` kullanılmaz. Hizmet açılmaz.

## Bu konaktaki test

Linux. Sistem paketi Erlang 25.3.2.8 ve RabbitMQ 3.12.1. Taşınabilir 4.1.4 arşivi OTP 26.2 ister. Bu imajda o OTP yok. Laboratuvar sistem ikilisiyle, hizmet olmadan, `127.0.0.1:41772` AMQP ve `127.0.0.1:41820` dağıtım ile kalktı. `guest` yok. Sır dosyası kipi 600. Yönetim eklentisi kapalı. `test_teslim_yineleme_dlq_ve_onaysiz_yeniden` bu turda çalıştı, atlanmadı.

`pytest tests`: 172 geçti, 0 kaldı, 3 atlandı. Toplam 175.

Atlananlar geçti sayılmaz:

- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok.

## Windows'ta hâlâ prova isteyenler

- `RabbitLab-MDORM.ps1` Kur, Baslat, Durdur ve Durum. Özet uyuşmazlığı, boş port, `guest` silme, ACL ve bayat PID arşivi.
- `Kur-MDORM.ps1` içindeki pika özet adımı.
- Tam `pytest` PowerShell 5.1 üzerinde. Bu oturum betiği orada çalıştırmadı.
