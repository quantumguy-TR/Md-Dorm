# MDORM 0.1.171.dev0 değişiklikleri

Göç yok (baş `0081_kisi_kurum_bag`).

- Yeni komut `mdorm grup yukle-liste --dosya <xlsx> [--kuru]`: grup firma listesi çalışma kitabını ("Vergi No" ve "Mersis-Ticaret Sicil" sayfaları) okur.
  - Her geçerli 10 haneli VKN için grup şirket listesine öneri açar (`grup_sirket`, ONAY_BEKLIYOR; VKN düz metin saklanmaz). Açık kaydı olan VKN için yeni öneri açılmaz.
  - VKN'si (şahıs işletmesinde TCKN'si) tek bir iş ortağı kartıyla eşleşen firmaya tarihli sicil kaydı yazar (`party_sicil`, kaynak ELLE, kart GRUP_LISTESI): merkez, şubeler (`party_sicil_sube`) ve yetkililer (`party_sicil_kisi`, YETKILI; şube yetkilisinin görevi "Şube yetkilisi: <şube>"). Yetki süresi tarihse `yetki_bitis` dolar; "Aksi karar alınıncaya kadar" metin olarak kalır.
  - Excel'in baştaki sıfırı yuttuğu 15 haneli MERSİS numaraları 16 haneye tamamlanır ve sayılır.
  - Çıktı yalnız sayıdır.
- `.xlsx` okuması bağımlılıksız (`mdorm/xlsx_oku.py`); openpyxl eklenmedi.
- Yeni ekran `/grup-sirket` (yalnız Veri Yönetimi): öneriler ve yayındaki kayıtlar, dört gözlü onay (öneren onaylayamaz), bir yıl içinde biten yetkiler. Ana veri sayfasından bağlantı.
- Kişi-kurum bağ önerisi: grup firma listesinden gelen sicilde kimlik numarası olmadığından ad tek bir gerçek kişi kartıyla uyuşursa öneri `ELLE` eşleşmesiyle açılır; onaylayan kimliği teyit eder. Diğer kaynaklarda maskeli TCKN koşulu aynıdır.
