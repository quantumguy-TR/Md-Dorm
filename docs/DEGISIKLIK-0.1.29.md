# MDORM 0.1.29.dev0 değişiklik notu

0.1.28.dev0 tabanı üzerine Windows PowerShell 5.1 provasının hataları kapatıldı. Paket özeti `8713ba3b6a0da50f32c13b539b78fb5242b3789aa678d001ca1709d851dfa169` idi. 0001–0009 göçleri değişmedi. Yeni göç yok. `tool_pin`, `app.launch` ve `mdorm_guard` duruyor. Üretim, UAT ve 86 madde kabulü değildir. Ağ kodu, gerçek MERSİS, MERNİS, Nexus ve CLM yoktur.

## 1. İlk kurulum grant'ı

Kök neden: `Goc-MDORM.ps1` alembic `0009_sozlesme_taslak` sonrasında her kipte `plan_clone_app_connect` çağırıyordu. Bu plan ve `02_grant_app.sql` yalnız `mdorm_restore_` kopyasına izin verir. `mdorm_dev` bu yüzden 92. satırda duruyordu.

Düzeltme: `-Mod ilk` ve `-OnayIlkKurulum` birlikteyken yeni `plan_initial_app_connect` yalnız `mdorm_dev` için CONNECT planlar. SQL kipi `mdorm_grant_mode=ilk` değilse eski kopya kuralı aynen durur. `ilk` kipinde ad tam `mdorm_dev` olmak zorundadır. Klon planı `mdorm_dev` için hâlâ SQL üretmez.

## 2. Başlatma ve kalıtsal PGPORT

Kök neden: `Baslat-MDORM.ps1` ortamda `PGPORT` varsa onu kullanıyordu. Canlı `55432` kalıtımı, proje kümesinin portuyla çelişince fail-closed oldu.

Düzeltme: Port `postgresql.conf` içindeki son açık `port` satırından okunur. Kalıtsal `PGPORT` karara girmez. Alt süreçten önce `PGPORT`, `PGHOST` ve diğer libpq değişkenleri yalnız süreç ortamında silinir; proje portu ve `127.0.0.1` yazılır. Kullanıcı veya makine ortamına yazılmaz.

## 3. Port testi ve py başlatıcısı

Kök neden: Test, PATH'e uzantısız bir Python metni koyuyordu. `Save-MdrmLaunchPort` bunu `Process.Start` ile açınca Windows "not a valid application" dedi.

Düzeltme: Windows'ta başlatıcı `py.cmd` olur ve `cmd.exe /d /s /c` ile gerçek `sys.executable` çalıştırılır. `py.exe` yolu değişmedi. Linux'taki shebang sürücüsü durur.

## 4. Boru testi ve PowerShell 5.1

Kök neden: `driver.ps1` UTF-8 BOM'suz yazıldı. PowerShell 5.1 dosyayı sistem ANSI kod sayfasıyla okudu. Türkçe eşleşme bozulunca betik exit 1 verdi. stderr içindeki 0x81 baytı Python'un cp1252 okuyucusunu düşürdü; pytest mesajı `None` kaldı.

Düzeltme: Sürücü UTF-8 BOM ile yazılır. Çıktı kodlaması UTF-8'e alınır. Python yakalama `utf-8` ve `errors=replace` kullanır.

## 5. Taşınabilirlik ve eksik laboratuvar

- `/bin/sleep` yerine çalışan Python kopyası uyutulur. Süreç kimliği Windows'ta süreç görüntüsünden, Linux'ta `/proc` üzerinden okunur.
- Yük örneği `/tmp` yerine `tempfile.gettempdir()` altına yazılır.
- `listening_ports()` Windows'ta `GetExtendedTcpTable` kullanır. API hata verirse boş küme dönmez.
- Ayrı kök birim testi, diskte duran canlı `MDORM-DEV` yolu yerine olmayan `C:\MDORM-YOK-0129` kullanır. Diskteki küme izi yine çelişirse `KOK` kalır.
- SIEM gönderimi ortam vekilini kullanmaz ve yönlendirmeyi izlemez. 302 hâlâ teslim değildir.
- `initdb` yoksa izole PostgreSQL testleri açık nedenle atlanır. Atlama geçti sayılmaz. `initdb` varken hata gizlenmez.
- `pika` yoksa `pytest.importorskip` toplama hatası yerine atlar. Broker yoksa bağlantı hatası da atlanır. İkisi de geçti sayılmaz.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 150 geçti, 0 kaldı, 4 atlandı. Toplam 154.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: bu konakta RabbitMQ broker yok.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok. Windows PowerShell 5.1 kanıtı değildir.

İzole PostgreSQL laboratuvarı bu konakta vardı; o testler atlanmadı ve geçti. Windows'ta `/usr/lib/postgresql/16/bin/initdb` yoksa aynı testler açık nedenle atlanır.
