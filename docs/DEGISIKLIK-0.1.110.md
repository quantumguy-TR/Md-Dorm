# MDORM 0.1.110.dev0 değişiklik notu

Head `0039_acl_saglik` durur. Katalog sayıları değişmedi.

- Geri alma ve yükseltme `app_user`, `app_session` ve benzeri tablolara yazmaz. Sahte sağlık kullanıcısı üretilmez.
- Eski sürüm; süreç yolu, sürüm dosyası, manifest özeti, dinlenen port, kimliksiz `hazir` sağlık ve sertifika parmak iziyle tanınır.
- `mdorm_saglik_geri` kaydı varsa yükseltme çıkış 1 verir. Silme otomatik değildir.
- `0035` inişi yayımlanmış göçteki gibi durur. `pgcrypto` düşürmez. Süper kullanıcı veya `mdorm_owner` sahibi uzantı inişi bozmaz.
- Uzantı listesi SHA-256 özetidir, imza değildir. Anlık görüntü yoksa geri alma ön denetimde çıkış 1 verir ve `pgcrypto` kurmaz.
- `GRANT OPTION` zinciri, yetkiyi veren rol olarak ve bağımlı önce kalkacak sırayla geri alınır. `CASCADE` yoktur.
- `0037` inişinde 8 argümanlı `mdorm_altin_onay` için `PUBLIC EXECUTE` kalkar.
- `127.0.0.2` kancası yalnız `MDORM_ENV=TEST` ve `MDORM_TEST_DINLEME=1` iken geçerlidir.
