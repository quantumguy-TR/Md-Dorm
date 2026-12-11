# MDORM 0.1.146.dev0 değişiklik notu

Grok devir notunda (9 Aralık 2026) açık kalan bulguların kapatılması. Yeni göç 0067 (yalnız yetki; tablo ve veri değişmez). Göç başı `0067_ornek_parametre_onay`.

## Düzeltmeler

- **Örnek parametre onayı (42501).** İkinci kişi onayı `permission denied for table example_parameter` veriyordu. Göç 0067 ve `deploy/sql/02_grant_app.sql` uygulama rolüne yalnız `status` ve `approved_by` sütunlarında güncelleme verir. Değer, not ve yazan değişmez.
- **B-2.** `tel_no`, `irtibat_tel`, `musteri_tel`, `sabit_hat` gibi sütun adları sabit hat bağlamı sayılır. `otel`, `telno` sayılmaz.
- **B-3.** `00` önekli yabancı numarada uzun hane grubu (`00 49 15112345678`) belirteçlenir.
- **B-4.** Liste hücresinde telefon bağlamı parça başına değil hücre başına bir kez taranır.
- **B-5.** Önüne harf ya da rakam bitişmiş IBAN yakalanır (bilinen ülke kodlarında her konum).
- **B-1.** `tests/test_rabbit_plan.py` ve `tests/fixtures/mdorm-0.1.100.tar` içindeki gerçek görünümlü Windows SID sentetik değerle değiştirildi. `tests/test_grok_acik_bulgular.py` bunu ve yukarıdaki dört maskeleme bulgusunu sınar.

B-6 (Nexus servis kimliği) 0.1.145'te kapanmıştı.

## Açık kalan

- W-145-1 … W-145-8 (Windows test düzeltmeleri) ve incelemenin sekiz küçük maddesi.
- `tests/fixtures/mdorm-0.1.100.tar` değişti; bunu kullanan `test_yukselt_109` PowerShell ister, Linux'ta atlanır, yeni arşivle Windows'ta koşmadı.
- Eski SID depo geçmişinde durur (depo özeldir).
