# MDORM 0.1.104.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı ve Nexus yazımı yoktur. 0.1.103 durur. Head `0036_bilet_dosya` durur. Kaynak katalog sayıları değişmez.

- Karar bileti göç ve kurulumda sahip bağlantısıyla yazılır. Uygulama süreci sahip bağlantısı istemez. Bilet yoksa sağlık `hazir` dönmez. Geri yükleme `pgcrypto` uzantısını da açar; bilet karşılaştırması bu uzantıya bağlıdır.
- Anahtar kurulumda rastgele üretilir ve `sir/karar.bilet` dosyasındadır. Sabit DEV anahtarı reddedilir. İmza kanonik JSON, kısa süreli ve tek kullanımlıktır. Rol tam eşleşir. `talep_eden` değişmez.
- Geri alma yeni paketin yetki dosyasını var olan tablolara daraltır. Üç hata senaryosunda yetki yerine gelirse çıkış 2'dir.
- Yeni kayıt önerisi var olan partiye bağlanmaz. Gerçek kişi sonucu CLM'e maskeli döner. Boş kapsam öneri ve onay `403` döner.
