# MDORM 0.1.186.dev0 yükseltme notu

Göç 0088_tur_duzeltme yeni bir tablo ekler (`party_tur_duzeltme`, yalnız eklemeli). Önkoşul 0.1.185 (göç 0087).

1. Yedek alın, kodu `kod-0.1.186` klasörüne açın. Gece Logo fark yüklemesiyle (02:00 İstanbul) çakıştırmayın.
2. Uygulamayı durdurun.
3. `alembic upgrade head` çalıştırın, ardından `02_grant_app.sql` betiğini uygulayın.
4. Başlatıcıyı çevirin (önceki hali `.onceki-0185` olarak saklanır) ve uygulamayı başlatın.
5. `mdorm tur-duzelt oner --kuru` ile sayıları görün, sonra `--kuru` olmadan çalıştırın. Komut kartları değiştirmez, yalnız ADAY yazar.
6. Adaylar `/tur-duzelt` ekranında (menü "Kart türü düzeltme") tüm kapsamlı Ana Veri Birimi tarafından gerekçeyle onaylanır ya da reddedilir. Onaylanan kart GERÇEK / KISISEL olur, sürümü bir artar.

Geri dönüş: onay verilmediyse alembic'i `0087_kyb_aday` sürümüne indirin (tablo silinir) ve önceki başlatıcıyı geri koyun. Onay verildiyse tür değişiklikleri entity_version'da önceki sürümle durur; geri çevirmek yedekten dönüş ister.
