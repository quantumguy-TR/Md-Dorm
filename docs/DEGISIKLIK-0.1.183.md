# MDORM 0.1.183.dev0 değişiklikleri (30.12.2026)

Kullanıcı soruları ve isteği: "Bunlar neden 0 gözüküyor" (Ana veri > Business Partner İş Ortağı, Gerçek Kişi ve Tüzel Kişi satırları 0); kart seçimi "Evet, 0.1.183 olarak düzelt"; ardından "Artık sentetik kayıtlar olmasın gerçek kayıtlarımız var".

Neden: Ana veri ekranları ilk geliştirmede yazılan deneme kayıtları için kurulmuştu ve yalnız adı `SENTETİK…` ile başlayan kayıtları sayıp listeliyordu. Gerçek Logo verisi asıl kayda geçip deneme kayıtları temizlenince sayaçlar 0 kaldı.

- Ana veri alan ekranları (`/anaveri/{alan}`) ve listeleri (`/anaveri/{alan}/{öğe}`) artık **gerçek kayıtları** sayar ve listeler. Deneme kayıtları hiçbir yerde gösterilmez ve sayılmaz (ad süzgeci + `sentetik_kayit` defteri).
  - İş ortağı: Gerçek Kişi = `party_type = GERCEK`, Tüzel Kişi = `party_type = TUZEL` (durum ayrımı yok).
  - Tür alanı olan öğeler türüne göre ayrılır (tahsilat kanalı, finans aracı, lokasyon, lojistik, gümrük, ortak hizmet). Markalar ada göre. Sözleşme taraf kartı: sözleşme kartında geçen iş ortakları. Geri kalan öğeler tablonun tamamıdır.
  - Ana veri kök ekranındaki alan toplamları da deneme kayıtlarını dışarıda bırakır.
- "Sentetik kayıt" sütunu "Kayıt" oldu; liste ve ayrıntıdaki "SENTETİK" etiketi ile üst başlıktaki "sentetik DEV" ibaresi kalktı ("DEV" kalır).
- Büyük tablolarda sayım yalnız kapsam sütunlarını okur, liste yalnız gereken sütunları okur.
- Veriye yazma yok, deneme kaydı silinmez. Göç yok.
