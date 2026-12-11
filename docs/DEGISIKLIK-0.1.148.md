# MDORM 0.1.148.dev0 değişiklik notu

Grok'un BRIEF-0.1.145-EK-TEK ve EK-WINDOWS tariflerinden kalanlar. Göç yok; göç başı 0068 durur.

## Maskeleme

- Noktalı sabit hat (`2dd.ddd.dd.dd`) telefon bağlamında belirteçlenir (B-2'nin kalan parçası).
- `telno`, `irtibat`, `iletisim` sütun adları ve hücre başındaki `T:` öneki telefon bağlamı sayılır (incelemenin 2. ve 4. küçük maddeleri). `hotel_no`, `intel_no`, `notlar`, `aciklama`, `ad`, `kod` bağlam değildir.
- Liste hücresinde süre sınaması eklendi (B-4 kanıt testi).

## Test taşınabilirliği (Windows, PowerShell 5.1, yükseltilmemiş oturum)

| Madde | Düzeltme |
| --- | --- |
| W-145-1 | `test_install_policy` kendi sahte profil kökünü `USERPROFILE` ve `HOME` olarak kurar. |
| W-145-2 | `/proc` kullanan test Linux dışında atlanır. |
| W-145-3 | Sembolik bağ ayrıcalığı yoksa (WinError 1314) dosya kopyalanır. |
| W-145-4 | Sağlık bileti ürünün `replace_private` yardımcısıyla yazılır. |
| W-145-6 | Karar: ürün veritabanında TEMP yetkisi istemez. Test, yetki yoksa 42501'i geçerli sonuç sayar; varsa gölge tabloyu sınar. |
| W-145-7 | Süre sınırı (2 sn) yalnız yükleme aşamasına uygulanır; boş paketli aynı komut taban alınır. |
| W-145-8 | Kök dizindeki `install-manifest.json` (kurulumun hedefte ürettiği dosya) taramadan adıyla çıkarılır. |
| Küçük 7 | Zaman aşımı testi koşuya özgü uyku süresi arar; paralel koşuda yanlış kırmızı vermez. |

Bu düzeltmeler Linux'ta sınandı; Windows'ta henüz koşmadı.

## Açık kalan

- **W-145-5.** Yükseltme ve geri alma betik testlerinin `pwsh` yokken `powershell.exe` ile koşması ve `psql`'e SQL'in UTF-8 bayt olarak verilmesi. Windows'ta denenerek yapılmalı.
- Bilinçli tasarım olarak kalanlar: telefon bağlamı olmayan sabit hat; ayraçsız `0049` + hane (meşru kodlarla çakışır); dokuz haneli tire grubu (aşırı belirteçleme, güvenli yön); virgülle gruplu IBAN uç biçimleri (yeniden ölçülmedi).
