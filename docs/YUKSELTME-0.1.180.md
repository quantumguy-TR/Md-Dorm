# MDORM 0.1.180.dev0 yükseltme notu

Göç 0086_aktarim_party_idx yalnız indeks ekler. 0.1.179 kurulu olmalıdır.

1. Yedek alın, kodu `kod-0.1.180` klasörüne açın.
2. Uygulamayı durdurun.
3. `alembic upgrade head` çalıştırın, ardından `02_grant_app.sql` betiğini uygulayın.
4. Başlatıcıyı çevirin (önceki hali `.onceki-0179` olarak saklanır) ve uygulamayı başlatın.
5. `mdorm altin-isaret oner --kuru` ile sayıya bakın, sonra `mdorm altin-isaret oner` çalıştırın.

Geri dönüş: alembic'i `0085_altin_isaret` sürümüne indirin ve önceki başlatıcıyı geri koyun.
