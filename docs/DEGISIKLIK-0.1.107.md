# MDORM 0.1.107.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı ve Nexus yazımı yoktur. 0.1.106 durur. Head `0039_acl_saglik` durur. Kaynak katalog sayıları değişmez.

- Sağlık sürümü ağa çıkmaz. Yükseltme manifestteki adres ve şemayla, yerel biletle sürümü doğrular.
- Geri alma, göçten önceki ACL anlık görüntüsünü birebir geri yazar. Fark 0 değilse başarı denmez.
- `0037_up.sql` yayımlanmış gövdesine döndü. Pencere, `PUBLIC EXECUTE` ve tutarlılık `0039` içindedir.
- Başlatma `GRANT_EKSIK` ile çıkış 0 vermez.
- BP-CLM 443 ve 80 yalnız okunur.
