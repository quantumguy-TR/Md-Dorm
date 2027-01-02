# MDORM 0.1.187.dev0 yükseltme notu

Göç 0089_dis_dogrulama yeni bir tablo ekler (`dis_dogrulama`, yalnız eklemeli). 0.1.186 kurulu olmalıdır (göç başı 0088).

1. Yedek alın (`Yedek-Veritabani.ps1`), kodu `kod-0.1.187` klasörüne açın.
2. Uygulamayı durdurun.
3. `alembic upgrade head`, ardından `02_grant_app.sql`.
4. Başlatıcıyı çevirin (önceki hali `.onceki-0186`) ve uygulamayı başlatın.
5. Sunucunun şu adreslere HTTPS (443) çıkışı olmalıdır: ec.europa.eu, webservicesp.anaf.ro, recherche-entreprises.api.gouv.fr,
   ares.gov.cz, wl-api.mf.gov.pl, avoindata.prh.fi, data.brreg.no, www.uid-wse.admin.ch, api.gleif.org;
   anahtar verilirse api.service.hmrc.gov.uk ve api.company-information.service.gov.uk.
6. Önce kuru koşu: `mdorm dis-dogrula tara --dosya <liste.csv> --kuru` (istek atmaz). Liste sütunları:
   `firma;kart_kodu;unvan;ulke;numara` (ülke ISO kodu ya da Türkçe adı; Yabancı müşteri kontrol xlsx'inden türetilebilir).
7. Gerçek koşu için komutun ortamında `MDORM_DIS_DOGRULAMA_ENABLED=1`, sonra aynı komut `--kuru` olmadan.
8. Aylık kontrol: `mdorm dis-dogrula tara --yenile` (zamanlanmış görev önerisi ayın 1'i, TR 03:00).

İsteğe bağlı anahtarlar (sır dosyası, ACL kapalı):
- Companies House: developer.company-information.service.gov.uk'da ücretsiz hesap, "REST" anahtarı; dosyada tek satır anahtar.
- HMRC: developer.service.hmrc.gov.uk'da uygulama kaydı, "Check a UK VAT number" API'sine abonelik, üretim onayı;
  dosyada `client_id=...` ve `client_secret=...`.

Geri dönüş: alembic'i `0088_tur_duzeltme` sürümüne indirin (tablo silinir) ve önceki başlatıcıyı geri koyun.
