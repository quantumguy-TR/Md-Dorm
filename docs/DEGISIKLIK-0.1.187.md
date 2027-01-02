# MDORM 0.1.187.dev0 değişiklikleri

- Yabancı iş ortağı doğrulaması (02.01.2027 kullanıcı: Kimya ihracat ülkelerinde "Hepsini yapalım"; bu sürüm 1. ve 2. grup,
  yani ücretsiz ve otomatik sorgulanabilen kaynaklar). Yeni tablo `dis_dogrulama` (göç 0089, yalnız eklemeli): her sorgu tarihli
  bir satırdır; kaynak, ülke, numara, sonuç (GECERLI / GECERSIZ / BULUNAMADI / FAAL_DEGIL / SERVIS_YOK / HATA), kaynaktaki unvan
  ve adres, karttaki unvanla benzerlik yüzdesi, Logo firma + kart kodu ve bağlanabildiyse iş ortağı kartı.
- Bağlayıcılar (`mdorm/dis_dogrulama.py`):
  - Anahtarsız: VIES (AB 27 + XI), Romanya ANAF, Fransa Annuaire des Entreprises, Çekya ARES, Polonya beyaz liste, Finlandiya
    PRH/YTJ, Norveç Brønnøysund, İsviçre UID, GLEIF (LEI).
  - Anahtarlı (dosya verilince açılır): İngiltere HMRC KDV (`MDORM_HMRC_ANAHTAR_DOSYASI`, client_id / client_secret),
    Companies House (`MDORM_COMPANIES_HOUSE_ANAHTAR_DOSYASI`).
  - Açık veri dosyası: indirilmiş ülke sicili CSV'sinde (Ukrayna, Moldova, İsrail, Letonya, Brezilya ...) ağ kullanmadan arama.
- Numaraya göre kaynak kendiliğinden seçilir (ör. FR KDV → VIES + SIREN ile Annuaire; FI → VIES + Y-tunnus ile PRH).
  Dışarı yalnız ülke kodu ve numara gider. İstek için `MDORM_DIS_DOGRULAMA_ENABLED=1` gerekir.
- Komut `mdorm dis-dogrula kaynaklar | tara | acik-veri | ozet`. `tara` 30 gün içinde başarıyla sorulmuş numarayı yeniden
  sormaz; `--yenile` aylık kontrol için hepsini yeniden sorar. Çıktıda yalnız sayılar vardır.
- Ekran `/dis-dogrulama` (menüde "Yabancı doğrulama"), yalnız tüm kapsamlı kullanıcı; iş ortağı sayfasında son sonuçlar.
- Sonuç kartı değiştirmez. Düzeltme Muhasebe ve Ana Veri Birimi kararıdır.
- Kapsam dışı (elle ya da belgeyle doğrulanan ülkeler): Rusya, Sırbistan, Gürcistan, BAE, Fildişi Sahili, Kamerun, Senegal vb.
