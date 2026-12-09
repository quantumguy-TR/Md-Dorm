# MDORM

Anaveri ve kural motorunun sentetik DEV dilimi. Geliştirici tasarım paketi v1.0’a göre yazıldı. Bu depo BPCLM üzerine kurulmamıştır; canlı Logo, canlı Nexus ve üretim verisi yoktur.

40a gereksinim matrisinin madde metinleri ekte olmadığı için 86 maddenin kabulü iddia edilmez. İz: `traceability/rapor.md`.

## Ne çalışır

- Altın kayıt önerisi, ayrı pozisyonun onayı, sürümlü kayıt.
- Kural yazımı, test, sentetik simülasyon, ayrı onay, gölge yayın, `decide` ve hash’li karar izi.
- Dört göz: açan veya yazan onaylayamaz.
- JDM Function düğümü reddedilir. Değerlendirme `zen-engine` 0.50.1 ile yapılır.
- Eksik PRM değeri ve katalogda kodu olmayan eşik, uydurulmadan `PARAMETRE_YAPILANDIRILMADI` veya `PARAMETRE_KATALOGU_YOK` döner.
- PostgreSQL 16, ICU `tr-TR`, geri alınabilir Alembic göçü.
- Salt eklemeli SHA-256 denetim ve karar zinciri: `python -m mdorm.cli audit verify`.
- SKU türetme, organizasyonun dört ekseni, lokasyon, sözleşme kartının iki kapısı, birleştirme ve ayırma.
- DMN karar tablosu içe aktarımı. Function düğümü ve desteklenmeyen öğeler reddedilir.
- Sentetik outbox tüketicisi yinelemeyi yutar. Canlı kuyruk kapalıdır.

## Çalıştırma

Ayrıntı `docs/KURULUM.md` içindedir. Özet:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.lock
# PostgreSQL 16 ICU tr-TR veritabanı ve mdorm_owner / mdorm_app rolleri
# var/dev.env depoya konmaz. MDORM_ENV=DEV ve MDORM_ALLOW_SYNTHETIC_OIDC=1 gerekir.
alembic upgrade head
psql -f deploy/sql/02_grant_app.sql
python -m mdorm.cli serve
```

Arayüz ve API geri döngüdedir. Port `MDORM_PORT` ile verilir. 8000 ve 8800 kullanılmaz. Boş port kendiliğinden seçilmez. Windows planı `docs/KURULUM-HEDEF.md` içindedir. PostgreSQL SQLite ile değiştirilmez. Operatör makinesinde 0.1.3 çalışır. Bu çalışma alanı oraya bağlanmaz. İncelenecek paket 0.1.144.dev0'dır. 0.1.77 düzeltmeleri durur. PID 7124 sabit koruma listesinde yoktur. 8000 portunu dinleyen süreçler ve C:\BPCLM altı dinamik korunur. Yerinde yükseltme prova kanıtı ister. Ağ açıklığı yerel kimlik ve HTTPS ile açılır. Yerel hesabın kapsamı sektör ve firma çiftidir. Boş kapsam kayıt ve onay görevi görmez. Sır dosyası Windows'ta ACL ile kapanır. CLM sözleşmesi `docs/CLM-TARAF-API.md` içindedir. Değişiklik notu `docs/DEGISIKLIK-0.1.144.md` içindedir. Boş kapsamlı lokasyon ve organizasyon birimine sektör ile firma, `POST /v1/bos-kapsam/{tur}/{row_id}` talebi ve `POST /v1/approvals/{task_id}/decision` onayıyla atanır. Yolu yalnız BT veya `tum` / `tum` açar. Açan kendi talebini onaylayamaz. Kapsam matrisi `traceability/anaveri-matrisi.json` içindedir. Bu resmi taşıma, UAT veya üretim değildir. Canlı yükseltme, bağımsız inceleme ve yeni akışın Windows provası olmadan onaylı değildir. Ölçüm `docs/OLCUM-0.1.7.md` içindedir ve yeniden koşulmamıştır. Boşluk matrisi `traceability/bosluk-matrisi.json` dosyasındadır. `pika` sürümü `requirements.lock` içindedir. Tekerlek özeti `deploy/pika.sha256` ve `requirements-lab.lock` içindedir. RabbitMQ laboratuvarı `docs/DEGISIKLIK-0.1.35.md` içindedir.

Sentetik giriş parola sormaz ve yalnız bu iki bayrak birlikteyken, geri döngü adresinde açılır.

## Test

```bash
.venv/bin/pytest tests
```

Windows'ta yedi laboratuvar testi `initdb.exe` arar. Sıra: `PGBIN\initdb.exe`, `MDORM_PG_ROOT\pgsql\bin\initdb.exe`, sonra bu paketin kökünde `pgsql\bin\initdb.exe`. Hiçbiri yoksa o testler atlanır. Atlama geçti sayılmaz. Makine PATH'i değişmez. Taşınabilir küme `Kur-TasinabilirPostgreSQL.ps1` sonrası kurulum kökünün `pgsql\bin` altındadır. Prova betiği süreç ortamına yazar ve pytest'i oradan çalıştırır:

```powershell
deploy\windows\Prova-Pytest.ps1 -InstallRoot C:\...\MDORM-DEV -PgRoot C:\...\MDORM-DEV -Calistir
```

`-PgRoot` verilmezse betik `-InstallRoot\pgsql\bin\initdb.exe` arar. Bulunamazsa yedi test atlanır; betik makineyi değiştirmez.

Yük testi, sızma testi ve canlı entegrasyon testi bu pakette yoktur ve geçmiş sayılmaz.
