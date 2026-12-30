# MDORM 0.1.179.dev0 yükseltme notu

Göç 0085_altin_isaret (yeni tablo; var olan veriye dokunmaz). 0.1.178 kurulu olmalıdır.

1. Yedek alın, kodu `kod-0.1.179` klasörüne açın.
2. Uygulamayı durdurun.
3. `alembic upgrade head` çalıştırın, ardından `02_grant_app.sql` betiğini uygulayın.
4. Başlatıcıyı çevirin (önceki hali `.onceki-0178` olarak saklanır) ve uygulamayı başlatın.
5. Önce `mdorm altin-isaret oner --kuru` ile sayıya bakın, sonra `mdorm altin-isaret oner` çalıştırın.
6. Ana Veri Birimi hesabıyla `/altin-isaret` ekranını açıp onay verin.

Geri dönüş: alembic'i `0084_kyb_sicil` sürümüne indirin ve önceki başlatıcıyı geri koyun. Bu işlem işaret tablosunu da kaldırır.
