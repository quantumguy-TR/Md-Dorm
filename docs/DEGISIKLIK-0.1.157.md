# MDORM 0.1.157.dev0 değişiklikleri

- Üretim ana verisinin asıl kayda geçişi (13 Aralık 2026 kararı: grup genelinde tekil kayıt + firma bağı, 702'den başlanır). Göç 0076: `uretim_firma_bag` tablosu; `aktarim_kod.durum` TERFI değerini alır, `aktarim_kod.hedef_id` sütunu.
- `mdorm/uretim_terfi.py`: malzeme `product` + `product_lifecycle`, ürün ağacı `bom_header` + `bom_line`, rota `routing_header` + `routing_operation`, sabit kıymet `fixed_asset` tablosuna geçer. Kayıtlar ONAYLI yazılır: isteyen yükleyen, onaylayan geçiren kişi; yükleyen geçiremez.
- Malzeme kuralı: aynı kod ve aynı ad başka firmada varsa var olan kayda bağlanır; aynı kod farklı adla varsa satır KOD_CAKISMA ile kalır. Yalnız "aynı ad farklı kod" sorunu taşıyan satır geçer ve birleştirme adayı diye işaretlenir. Logo kart türü 4 (sabit kıymet kartı) malzeme sayılmaz.
- Yaşam döngüsü: kart kullanımdaysa ya da son 24 ayda hareket gördüyse AKTIF, değilse DURDURULDU (Logo'daki pasif işareti tek başına güvenilir değil).
- Ürün ağacı: yalnız girdi satırları (Logo satır türü 0) bileşen olur; ana ürünü ya da bir bileşeni geçmemiş reçete kalır. Satır türü 1 ve 3 teyit bekler, alınmaz.
- Sabit kıymet firmaya aittir: kod `<firma>-<kart kodu>/<kayıt kodu>`; iptal edilmiş kayıt alınmaz. Tutar ve amortisman yoktur. İş istasyonunun asıl tablosu yoktur, ara tabloda kalır.
- Ekran: Aktarım > "Üretim verisini asıl kayda geçir" (firma başına durum, "Önce say", geçiş düğmesi; malzeme her basışta en çok 5.000). Ana veri > Üretim sayfasında "Asıl kayda geçen" sütunu. Komut: `aktarim uretim-terfi-say --firma <firma>` yalnız sayar.
- Asıl tablolarda silme yoktur: geçiş geri alınmaz, yalnız yedekten dönülür. Birleştirme adaylarının birleştirilmesi ve firmalar arası barkod eşlemesi bu sürümde yoktur.
