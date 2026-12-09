# MDORM 0.1.111.dev0 değişiklik notu

Head `0039_acl_saglik` durur. Katalog sayıları değişmedi. Yayımlanmış göç baytları 0.1.108 ile aynıdır.

- Windows kanıtı `Get-NetTCPConnection` ve `Get-CimInstance Win32_Process` ile dinleyen süreci okur. Çalışma dizinine bakılmaz.
- Linux sürümü, sürecin yüklediği paket yolundan okunur.
- `mdorm_saglik_geri` kaydı çıkış 1 verir. Tetik kaldırılmaz, satır silinmez. Not yalnız 0.1.109 öncesi yedek veya güvenlik incelemesi der. Denetim raporu salt okumadır.
- `0032` inişindeki kabul edilen fark yalnız `mdorm_rol_var` ve yetki metnidir.
- Döngüsel `GRANT OPTION` ön denetimde çıkış 1 verir.
- Uzantı özeti HMAC veya DPAPI ile korunmaz. Bu kabul edilen risktir.
