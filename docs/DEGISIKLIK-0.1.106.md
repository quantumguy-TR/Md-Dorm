# MDORM 0.1.106.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı ve Nexus yazımı yoktur. 0.1.105 durur. Head `0038_karar_tutar` durur. Kaynak katalog sayıları değişmez.

- HTTP yükseltme sağlığı sertifika istemez. HTTPS sertifika parmak iziyle doğrulanır.
- Geri alma eski sürümün yetki dosyasını uygular ve kümenin tam eşleşmesini denetler. 0.1.100 öznitelik yayın onayı `INSERT` ile çalışır.
- Onay gövdesinde `karar` zorunlu, ek alan yasak, değer yalnız `ONAY` veya `RED`.
- Eksik sır alanları yükseltmeyi çıkış 1 ile, değişiklik yapmadan durdurur.
- Kullanılmış imza numaraları 120 saniye sonra silinir. `0037` inişi ek sütunları da kaldırır.
