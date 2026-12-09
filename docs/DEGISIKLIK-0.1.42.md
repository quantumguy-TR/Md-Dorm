# MDORM 0.1.42.dev0 değişiklik notu

0.1.41 Windows provasının ve servis sır testi düzeltmesinin üzerine küçük bir sürümdür. DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Ürün ACL kuralı değişmedi.

## erl.ini

0.1.41 çift ters eğik çizgiyi yazdı; `erlexec.dll` yolu düzeldi. Broker yine çıkış 1 verdi: `Could not find key Progname in section erlang`. OTP 27.3.4 kurulumcusunun `[erlang]` bölümü üç anahtardır: `Bindir`, `Progname=erl`, `Rootdir`. Yollar kaçışlı ters eğik çizgiyle, dosya ASCII ve BOM'suzdur. Zip dağıtımında ayrı `Install.exe -minimal` adımı yoktur; bu üç anahtar o kurulumcunun yazdığı bölümdür.

## Laboratuvar yardımcıları

Windows pytest `PGBIN` süreç PATH'ine eklenmeden koştu. `initdb.exe` ve `pg_ctl.exe` tam yoldan kalktı; sonraki `psql` adsız çağrıldı ve `WinError 2` verdi. Her PostgreSQL yardımcısı bulunan `PGBIN` içinden `.exe` ile çözülür. Dosya yoksa `shutil.which` yedektir.

Küme `pg_ctl start` sonrası kurulum düşerse de `stop -m immediate` finalizer içinde çalışır. Test hatası kümeyi açık bırakmaz.

`test_goc_koku_arsiv_yolundan_bagimsiz` atlama iletisinin güncel metnini arar.

Servis sır testi, açık `S-1-1-0` ACE'sini sahip `(R)` vermeden önce `icacls /remove` ile siler ve sonda bu SID'in kalmadığını doğrular.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 191 geçti, 0 kaldı, 4 atlandı. Toplam 195.

Atlananlar geçti sayılmaz. Bu paket Windows'ta yeniden prova edilmedi: `Progname=erl` sonrası `rabbit.pid`, `guest` silinmesi, `connection.env` ve teslimat operatör makinesindedir.
