# MDORM 0.1.185.dev0 değişiklikleri

- KYB unvan adayı (30.12.2026 kullanıcı: 92 aday için "Yazalım"). Vergi numarasıyla fraud.com KYB Radar'da bulunamayan tüzel
  kartlar için ücretsiz aramada unvanla bulunup MERSİS numarasıyla doğrulanan aday kayıt, yeni tablo `party_kyb_aday`
  (göç 0087, yalnız eklemeli; ADAY / ONAYLANDI / REDDEDILDI).
- Komut `mdorm sicil kyb-aday-yukle --dosya <jsonl> [--kuru]`: istek atmaz; yalnız son sicil satırı KYB "bulunamadı" olan
  tüzel kartlara ADAY yazar, aynı MERSİS ile güncel satırı olanı atlar.
- Ekran `/kyb-aday` (menüde "KYB adayları"): tüm kapsamlı Ana Veri Birimi gerekçeyle onaylar ya da reddeder; öneren
  onaylayamaz. Onayda kartın KYB sicil satırı (kart ARAMA) adayın arama sonucuyla yazılır, ham'da `eslesme` notu kalır.
  Onaya kadar adayın bayrağı ve bandı kartın siciline ve risk kurallarına yansımaz. İş ortağı sayfasında aday durumu görünür.
