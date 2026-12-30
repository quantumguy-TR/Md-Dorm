# MDORM 0.1.185.dev0 yükseltme notu

Göç 0087_kyb_aday yeni bir tablo ekler (`party_kyb_aday`, yalnız eklemeli). 0.1.184 (göçsüz) kurulu olmasa da olur; 0.1.183 ya da üstü yeterlidir.

1. Yedek alın, kodu `kod-0.1.185` klasörüne açın.
2. Uygulamayı durdurun.
3. `alembic upgrade head` çalıştırın, ardından `02_grant_app.sql` betiğini uygulayın.
4. Başlatıcıyı çevirin (önceki hali `.onceki-<eski sürüm>` olarak saklanır) ve uygulamayı başlatın.
5. Doğrulanmış aday dosyasıyla önce `mdorm sicil kyb-aday-yukle --dosya <jsonl> --kuru`, sonra `--kuru` olmadan çalıştırın.
6. Adaylar `/kyb-aday` ekranında tüm kapsamlı Ana Veri Birimi tarafından onaylanır ya da reddedilir.

Geri dönüş: alembic'i `0086_aktarim_party_idx` sürümüne indirin (tablo silinir) ve önceki başlatıcıyı geri koyun.
