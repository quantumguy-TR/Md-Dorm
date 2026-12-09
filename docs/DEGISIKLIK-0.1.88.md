# MDORM 0.1.88.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.87 durur.

- Yetki daraltması `to_regclass` kullanır. Bölümlü tablo yok sayılmaz.
- Olmayan tablo, hâlâ var olan tabloları içeren ifadenin tamamını yoruma almaz. Yalnız o ad listeden çıkar. Var olan tabloların `REVOKE` satırı durur.
- Aynı şemada daraltılmış dosya özgün dosyayla aynıdır.
- Eski `02_grant_app.sql` içindeki `decision_trace` bölüm döngüsü geri yüklemede uygulanır.
- Çapraz sürüm testi git arşivi istemez. Eski paketler `tests/fixtures/eski/` içindedir.
