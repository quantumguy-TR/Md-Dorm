# MDORM 0.1.161.dev0 değişiklikleri

- Üretim geçiş ekranı (`/aktarim/uretim`), 14.12.2026 kullanımından çıkan düzeltmeler:
  - "Bekleyen satır" yerine üç ayrı sayı: şimdi geçebilecek, basmakla geçmeyecek (malzeme sayılmayan sabit kıymet kartları ve karar bekleyen satırlar), bekleyen ürün ağacı.
  - Her firmada son basışın sonucu (denetim kaydından) görünür; geçecek satır kalmayınca düğme çıkmaz.
  - "Ürün ağaçlarını da geçir" kutusu kaldırıldı ve istek sunucuda reddedilir (409 RECETE_TEYIT_BEKLIYOR): Logo satır türü 1 ve 3 üretimce teyit edilene kadar ürün ağacı ekrandan geçmez (`uretim_terfi.RECETE_TEYITLI`).
- Göç `0078_recete_teyit`: `uretim_firma_bag.teyit_bekleyen_satir`. Asıl kayda geçmiş reçetelerde alınmayan (türü 0 ve 4 dışındaki) satır sayısı; var olan bağlar ara tablodan doldurulur. Sıfırdan büyükse reçete ekranda "teyit bekliyor (eksik olabilir)" görünür. Kullanıcı kararı 14.12.2026: bu reçeteler yerinde kalır, teyit gelince eksik satırlarla yeni reçete sürümü açılır.
