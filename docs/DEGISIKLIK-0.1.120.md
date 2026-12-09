# MDORM 0.1.120.dev0 değişiklik notu

Head `0046_kimlik_kilit`. Katalog sayıları değişmedi. 0001–0045 yükseltme baytları durur. `0045_down.sql` 0044 eşitlemesini geri kurar.

- Onaylayan oturumdan gelir. Yerel ve OIDC kimliği ürün yazar. `veri_yonetimi` ve `kvkk` atanır.
- Aktiflik sözleşme kartı ve CLM onay kaydı ister. Uygulama rolü kimlik, dayanak ve onaycı yazamaz.
- Hukuk ve CLM okur. Finans alanları dar roldedir. Okuma yoksa karar `KESIN_ENGEL` döner.
- Ad onayı `approved_by` yazar. `party.status` yaşamı yükseltmez.
