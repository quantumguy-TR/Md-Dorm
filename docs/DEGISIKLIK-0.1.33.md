# MDORM 0.1.33.dev0 değişiklik notu

0.1.30 Windows PowerShell 5.1.20348 provasının yeni açıklarını 0.1.32 tabanında kapatır. Göçler, `tool_pin`, `app.launch` ve `mdorm_guard` aynıdır. Üretim, UAT ve 86 madde kabulü değildir. 0.1.32 bağımsız incelemesi bu sürüme ayrıca işlenmedi.

## Kök neden ve düzeltme

1. `listening_ports()` IPv6 için `TCP_TABLE_BASIC_LISTENER` kullanıyordu. Windows bu sınıfta `GetExtendedTcpTable` hata 87 (`ERROR_INVALID_PARAMETER`) verir. `serve` preflight bu yüzden düşüyor, health 200 gelmiyordu. IPv4 ve IPv6 artık `TCP_TABLE_OWNER_PID_LISTENER` ile `MIB_TCPROW_OWNER_PID` (24 bayt) ve `MIB_TCP6ROW_OWNER_PID` (56 bayt) okunur. Boyut `ERROR_INSUFFICIENT_BUFFER` döngüsüyle alınır. API hatası yine boş küme yerine hata verir.

2. Windows aday süreci kopyalanmış `python.exe` idi. Venv başlatıcısı yanında `pyvenv.cfg` arar ve 106 ile çıkar. Windows'ta aday, `--without-pip` ile kurulan gerçek venv'dir. Linux kopyası ve `PYTHONHOME` durur. Süreç ölürse test kalır.

3. İzole laboratuvar yalnız `/usr/lib/postgresql/16/bin/initdb` arıyordu. Windows'ta `PGBIN\initdb.exe` ve `MDORM_PG_ROOT\pgsql\bin\initdb.exe` bakılır. İkisi de yoksa açık nedenle atlanır. Atlama geçti sayılmaz.

4. Çöken `serve` stale `app.pid` bırakınca Durdur, `FILETIME yok` diye PostgreSQL adımına varmıyordu. Kayıtlı PID yaşamıyorsa veya başlangıç zamanı `app.started` ile uyuşmuyorsa kayıt `stale-` klasörüne taşınır, silinmez ve yeni `app.started` yazılmaz. Seçilen süreç yoktur. `-IncludePostgres` yalnız kendi `pg_ctl -D` kökünü durdurur.

## 0.1.32 incelemesinden eklenenler

5. `requirements.lock` içinde yalnız `pypdf` satırında `--hash` vardı. pip bu yüzden `--require-hashes` kipini açıyor ve hash'i olmayan diğer satırlarda `pip install -r requirements.lock` kırılıyordu. Hash kilitten çıkarıldı. Beklenen tekerlek özeti `deploy/pypdf.sha256` içindedir. Resmi pip komutu ayrı testte geçer.

6. Canlı uvicorn, `File()` ile gövdeyi uçtan önce geçici dosyaya yazıyordu. Sınır artık ASGI katmanında: `Content-Length` sınırın üstündeyse gövde okunmadan 413 döner. Akışta sınır aşılırsa uygulama çağrılmaz. 48 MiB deneme gerçek uvicorn ile 413 verdi ve geçici dosya oluşmadı.

7. Süre aşımında daemon iş parçacığı kalıyordu. Ayrıştırma alt süreçte çalışır. Süre dolunca süreç sonlandırılır. Test, canlı çocuk süreç kalmadığını ölçer.

8. Hukuk kuyruğu bütün kiracıları listeliyordu. Kayıtlar sözleşme kapsamına göre süzülür. 702 hukukçusu 701 kartını görmez.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 163 geçti, 0 kaldı, 4 atlandı. Toplam 167.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: `pika` uygulama kilidinde yok.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok. Windows PowerShell 5.1 kanıtı değildir.

`GetExtendedTcpTable` bu Linux konağında çağrılmadı. Satır boyutları 24 ve 56 burada doğrulandı.
