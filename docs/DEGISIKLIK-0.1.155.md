# MDORM 0.1.155.dev0 değişiklikleri

- Toplu aktarım: üretim ana verisi. Göç 0074: `aktarim_parti.veri_seti` ve `aktarim_kod.veri_seti` yedi yeni değer alır (malzeme, urun_agaci, urun_agaci_satir, rota, rota_satir, is_istasyonu, sabit_kiymet); `aktarim_kod.ust_kod` sütunu.
- Komut: `aktarim yukle-uretim --veri-seti <set> --dosya <csv> --kaynak <ad> [--firma]`. Çıktı yalnız sayıdır.
- Denetimler: kod boş, ad boş, firma tanımsız, kod tekrarı, aynı ad farklı kod, ana ürün boş ya da kartsız, bileşen kartsız, miktar geçersiz, satırın ürün ağacı ya da rotası yok.
- Ekran: Aktarım > kodlar sayfası üretim yüklemelerini de listeler ve düzeltir; Ana veri > Üretim sayfasında tüm kapsamlı ana veri birimi "Kaynaktan aktarılan" ve "Temiz" sayılarını görür.
- Asıl tablolara (product, bom_header, routing_header, fixed_asset) terfi yoktur: Logo kodu firma içinde, asıl tablo kodu grup genelinde tekildir; tekilleştirme kuralı kararı bekler. Sabit kıymette tutar ve amortisman alınmaz.
