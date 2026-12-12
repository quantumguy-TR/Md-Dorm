# MDORM 0.1.156.dev0 değişiklikleri

İş ortağı riski (12 Aralık 2026 kararı): iki katman.

- Göç 0075_risk: `party_risk` tablosu (yalnız eklenir). KURAL satırı kuralların bulgusu ve önerisi, KARAR satırı Satınalma, Finans ya da Hukuk'un gerekçeli kararı (kural satırına bağlı, isteğe bağlı geçerlilik bitişi).
- Geçerli seviye yalnız birim kararıdır; karar yoksa ya da süresi dolduysa "Değerlendirilmedi". Ölçek: Düşük, Orta, Yüksek, Değerlendirilmedi.
- Kurallar (RISK-KURAL-1) puan ve eşik kullanmaz, sıralıdır: bloke kayıt, sicilde terkin/tasfiye/kapanış, iflas/konkordato (kritik → Yüksek önerisi); sicilde bulunamadı, bir yıldan eski sicil, kimlik yok, kimlik denetim hanesi tutmuyor (uyarı → Orta); tüzel kişide sicil sorgusu yok (eksik bilgi → Değerlendirilmedi).
- Yeni roller: risk_satinalma, risk_finans, hukuk ("Rol ver" ile).
- Ekranlar: /risk (karar bekleyenler), /risk/{kayıt} (bulgular, karar, geçmiş); iş ortağı sayfasında risk özeti.
- CLM okuma ucu: GET /api/v1/taraf/risk/{mdorm_id} (CLM_OKUYUCU, kapsamla; gerekçe metni dönmez).
- Komut: `risk hesapla [--azami N] [--party-id ...]`, `risk ozet` (çıktı yalnız sayı).
