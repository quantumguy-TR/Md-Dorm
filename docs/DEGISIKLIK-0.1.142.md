# MDORM 0.1.142.dev0 değişiklik notu

DEV paketidir. Kabul tutanağı değildir. Head `0063_nexus_damga`. Yeni SQL göçü yoktur.

Windows sınama koşumu `psql` ortamını, `pg_dump` tam yolunu ve PowerShell 5.1 çıktı kodlamasını düzeltir. ACL kararı, sahip ataması ve salt okunur sır dosyası gevşetilmedi.

`Nexus-Aktar-MDORM.ps1` yönlendirilmiş çıktıyı BOM'suz UTF-8 yazar. `psql` boş hata verirse mesajda çıkış kodu ve komut adı durur.

Sınama sayımı `docs/YUKSELTME-0.1.142.md` içindedir.
