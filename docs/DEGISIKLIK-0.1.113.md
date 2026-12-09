# MDORM 0.1.113.dev0 değişiklik notu

Head `0039_acl_saglik` durur. Katalog sayıları değişmedi.

- stdin BOM'suz UTF-8 bayt olarak yazılır. JSON girişleri `read_json_stdin` kullanır.
- Medium IL'de boş `ExecutablePath`, `QueryFullProcessImageNameW` ile okunur. İkisi de boşsa `YOL_OKUNAMADI`.
- Dinleyen, başlatıcıdan önce doğmuş sayılmaz. `app.pid` dosyası başlatıcıdan eskiyse PID yeniden kullanımı reddedilir.
- Manifest joker adresi yalnız geri döngü dinleyicisini kabul etmez.
- CLM bütçe testleri kodla aynı UTC gününü kullanır.
