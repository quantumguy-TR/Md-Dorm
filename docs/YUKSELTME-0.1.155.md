# MDORM 0.1.155.dev0 yükseltme notu

DEV içindir. 0.1.154'ten bir göç vardır: 0074 (iki denetim kısıtı genişler, `aktarim_kod.ust_kod` sütunu ve iki dizin eklenir; var olan veri değişmez).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat; sağlık `hazir`; `audit verify`.

Üretim verisinin yüklenmesi (firma başına, bu sırayla; çapraz denetimler önce yüklenen listeye bakar):

    aktarim yukle-uretim --veri-seti malzeme          --dosya malzeme_<firma>.csv          --kaynak logo --firma <firma>
    aktarim yukle-uretim --veri-seti urun_agaci       --dosya urun_agaci_<firma>.csv       --kaynak logo --firma <firma>
    aktarim yukle-uretim --veri-seti urun_agaci_satir --dosya urun_agaci_satir_<firma>.csv --kaynak logo --firma <firma>
    aktarim yukle-uretim --veri-seti rota             --dosya rota_<firma>.csv             --kaynak logo --firma <firma>
    aktarim yukle-uretim --veri-seti rota_satir       --dosya rota_satir_<firma>.csv       --kaynak logo --firma <firma>
    aktarim yukle-uretim --veri-seti is_istasyonu     --dosya is_istasyonu_<firma>.csv     --kaynak logo --firma <firma>
    aktarim yukle-uretim --veri-seti sabit_kiymet     --dosya sabit_kiymet_<firma>.csv     --kaynak logo --firma <firma>

Dosya UTF-8, ayraç noktalı virgül, ilk satır başlık. Aynı dosya ikinci kez yüklenmez.

Geri dönüş: başlatıcıyı önceki klasöre çevir, `alembic downgrade 0073_sicil` (üretim aktarım satırları silinir).
