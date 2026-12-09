# MDORM 0.1.108.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı ve Nexus yazımı yoktur. 0.1.107 durur. Head `0039_acl_saglik` durur. Kaynak katalog sayıları değişmez.

- Geri yükleme yedeğin uzantı listesini kurar. `pgcrypto` yedekte yoksa kurulmaz.
- Yetki `GRANT`/`REVOKE` ile geri gelir. `pg_shdepend` ACL bağı da eşlenir.
- Eksik bootstrap sırı yükseltme ve geri almayı çıkış 1 ile durdurur.
- Yayımlanmış `0037` ve `0038` 0.1.106 baytlarıdır.
