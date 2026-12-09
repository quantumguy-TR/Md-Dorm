# MDORM 0.1.41.dev0 değişiklik notu

0.1.40 Windows provasının üzerine küçük bir düzeltmedir. DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yetim `epmd` durdurması durur.

## erl.ini

`run\broker.log`: `Could not load module C:Usersmdorm.operator...bin\erlexec.dll`. `erl.exe` ini satırında tek ters eğik çizgiyi kaçış sayar. `bin\erl.ini` artık OTP kurulumcusu gibi ASCII, BOM'suz ve çift ters eğik çizgiyle yazılır (`Bindir=C:\\Operator\\...\\bin`). Yazmayı `mdorm.rabbit_lab erlini` yapar. Tek satır olmayan veya ASCII olmayan yol reddedilir. Broker yine pid oluşmadan `connection.env` yazmaz.

## Test düzeltmeleri

`test_f11_yonlendirme_teslim_degil` ürün kodu yüzünden değil, test saplaması yüzünden kaldı. `deliver` yönlendirmeyi izlemez (`follow_redirects=False`, `trust_env=False`) ve 302'yi `http` alanına koyar. Saplama POST gövdesini okumadan soketi kapatınca Windows bağlantıyı 302 kayda geçmeden sıfırladı. `httpx` `HTTPError` verdi; yeniden deneme sonucunda `http` anahtarı yoktur. Saplama önce gövdeyi okur.

`test_sandbox_mevcut_kume_yanlis_kok_yazmaz` `WinError 1314` ile düştü. Sembolik bağ ayrıcalığı yoksa bağ kurulmaz, testin geri kalanı sürer. Yönetici istenmez.

`test_servis_belirteci_varsayilan_kapali_ve_devde_acilir` ürün ACL kuralını değiştirmez. POSIX `chmod` Windows DACL'ini sıkılaştırmaz. Test, geçici sır dosyasına `icacls` ile önce `S-1-1-0` okuma, sonra yalnız sahip `(R)` ve mirassız DACL yazar.

Yedi laboratuvar testi `initdb.exe` için `PGBIN`, `MDORM_PG_ROOT\pgsql\bin` ve paket kökündeki `pgsql\bin` düzenine bakar. `deploy\windows\Prova-Pytest.ps1` bu yolları süreç ortamına yazar. Makine PATH'i değişmez. Bulunamazsa testler atlanır. Atlama geçti sayılmaz.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 190 geçti, 0 kaldı, 4 atlandı. Toplam 194.

Atlananlar geçti sayılmaz. Bu paket Windows'ta yeniden prova edilmedi: `erl.ini` sonrası `rabbit.pid`, `base\log`, `guest` silinmesi, `connection.env` ve teslimat operatör makinesindedir.
