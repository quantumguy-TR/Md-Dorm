# MDORM 0.1.126.dev0 değişiklik notu

DEV içindir. Kabul iddiası yoktur. Yeni göç `0052_aktivasyon_kilit`.

- `0051` inişi `party` UPDATE ve `PUBLIC` icra vermez. İşlev ACL kopyası inişte aynen kurulur.
- Aktivasyon sütununu uygulama rolü değiştiremez. Kart kimliği çakışması 409 döner.
- OIDC varsayılan kapalıdır. JWKS yalnız https kabul eder.
- Segment ve kredi eşiği uydurulmaz. Sentetik arama süresi kaydedilir. Dış kapılar karar metniyle kapalıdır.
