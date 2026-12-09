# MDORM kurulum kılavuzu

Bu kılavuz sentetik DEV içindir. BPCLM, üretim sunucusu, canlı Logo ve canlı Nexus hedeflenmez. Betikler güvenlik duvarını, ortak PATH’i, başka veritabanını, başka hizmeti ve vekili değiştirmez.

## 1. Ön koşullar

- Python 3.12
- PostgreSQL 16, ICU ve `pg_trgm`, `unaccent`, `btree_gist`
- Veritabanı şu şekilde açılır: `LOCALE_PROVIDER = icu`, `ICU_LOCALE = 'tr-TR'`
- İki rol: `mdorm_owner` (göç) ve `mdorm_app` (uygulama, DELETE yok, denetim tablolarında UPDATE yok)
- Boş bir TCP portu. 8800 Nexus portudur ve reddedilir. Betik boş port aramaz.

Linux’ta paket kurulumu bu deponun sanal ortamına yapılır. Sistem geneline `pip install` yapılmaz.

## 2. Sırlar

`var/dev.env` depoya girmez. En az şunlar gerekir:

```
MDORM_ENV=DEV
MDORM_ALLOW_SYNTHETIC_OIDC=1
MDORM_HOST=127.0.0.1
MDORM_PORT=<dolu olmayan port>
MDORM_DATABASE_URL=postgresql+psycopg://mdorm_app:...@127.0.0.1:5432/mdorm_dev
MDORM_DATABASE_URL_OWNER=postgresql+psycopg://mdorm_owner:...@127.0.0.1:5432/mdorm_dev
```

`MDORM_LOGO_WRITE_ENABLED` ve `MDORM_EXTERNAL_LIVE_CALLS` true ise süreç açılmaz. DEV dışında sentetik kimlik açılmaz; OIDC adresi https, veritabanı `sslmode=require` olmadan açılmaz.

Göçten sonra uygulama sürecinde sahip bağlantısı taşınmamalıdır. `scripts/gelistir.sh` sahip değişkenini kaldırır.

## 3. Göç ve yetki

```bash
.venv/bin/pip install -r requirements.lock
alembic upgrade head
psql "host=127.0.0.1 dbname=mdorm_dev user=mdorm_owner" -f deploy/sql/01_extensions.sql
psql "host=127.0.0.1 dbname=mdorm_dev user=mdorm_owner" -f deploy/sql/02_grant_app.sql
alembic downgrade base   # geri alma denemesi, ayrı veritabanında
alembic upgrade head
```

Uzantılar süper kullanıcı adımıdır ve yalnız MDORM veritabanına uygulanır.

## 4. Ön kontrol ve servis

```bash
python -m mdorm.cli preflight --port "$MDORM_PORT" --path /opt/mdorm-dev
python -m mdorm.cli serve
```

Ön kontrol işletim sistemi, hostname, bellek, dinlenen portlar ve hedef yol çakışmasını okur. Süreç argümanı ve ortam sırları yazılmaz.

Linux dosya kopyası:

```bash
deploy/linux/kur-mdorm.sh --env DEV --port 8741 --root /opt/mdorm-dev --preflight-only
deploy/linux/kur-mdorm.sh --env DEV --port 8741 --root /opt/mdorm-dev --apply
```

`--apply` olmadan dosya kopyalanmaz. Kaldırma yalnız `install-manifest.json` bulunan kökü siler:

```bash
deploy/linux/kaldir-mdorm.sh --root /opt/mdorm-dev
```

## 5. Windows Server 2022

Hedef komutları `docs/KURULUM-HEDEF.md` içindedir. Gözlem `docs/HEDEF-ON-KONTROL.md`, bağımlılık seçenekleri `docs/PROVISION-WINDOWS.md`. Makineye bu oturumda bağlanılmadı ve kurulum yapılmadı.

Gözlem anında `py -3.12` Python 3.12.10 idi. Betik genel pip ve PATH’e dokunmaz. Port 8000’deki mevcut `python` süreci kullanılmaz. `python3` çağrılmaz.

`C:\TEMP` gözlemde yoktu. Betik onu oluşturmaz. Operatör klasörü açmayı seçtikten sonra paketi kopyalar. Port betiğe verilir; 8000, 8800, 80 ve 443 reddedilir. Başka bir port ancak `netstat` ile boş görünürse kabul edilir.

```powershell
C:\TEMP\MDORM\deploy\windows\Plan-Bagimlilik.ps1
C:\TEMP\MDORM\deploy\windows\Kur-MDORM.ps1 -Env DEV -Port <ölçülen-port> -InstallRoot C:\MDORM-DEV -PreflightOnly
```

`-Apply` PostgreSQL kurmaz. Veritabanı ayrı onaya bağlıdır. SQLite yoktur.

`-Apply` olmadan hizmet, güvenlik duvarı ve PATH değişmez. Windows hizmeti kendiliğinden kurulmaz. Betikler hedefte çalıştırılmadı.

RabbitMQ laboratuvarı aynı sınırdadır. `RabbitLab-MDORM.ps1` Kur, Baslat, Durdur ve Durum alır. Ayrıntı `docs/KURULUM-HEDEF.md` ve `docs/DEGISIKLIK-0.1.35.md` içindedir. Linux eşdeğeri `deploy/linux/rabbit-lab.sh` sistem `rabbitmq-server` veya doğrulanmış generic-unix arşivini laboratuvar klasöründe açar. Hizmet kurulmaz.

## 6. Kimlik

Sentetik DEV’de giriş ekranı pozisyon kodu seçtirir. Kişi adı yazılmaz. Üretimde standart OIDC (issuer, audience, JWKS, istemci kimliği ve sırrı) yapılandırılır. Sağlayıcı kararı A-03 açıktır; Google veya Entra’ya bağlanılmaz.

## 7. Doğrulama

```bash
python -m mdorm.cli audit verify
python -m mdorm.cli trace verify
```

Zincir başının sunucu dışına kopyalanması için dizin yapılandırılmamıştır. Bu boşluk bilinçlidir.
