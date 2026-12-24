# MDORM 0.1.175.dev0 yükseltme notu

DEV içindir. Göç 0083_urun_teknik (yeni tablo `urun_teknik`, yalnız eklenir). 0.1.174 kurulu olmalıdır. Belirteç dosyası ve ortam değişkenleri aynı kalır. `deploy/sql/02_grant_app.sql` yeni tabloya yalnız SELECT ve INSERT verir.

Kurulum ve geri dönüş önceki sürümlerle aynıdır. Geri dönüşte 0083_down tabloyu siler; başka tabloya dokunmaz.

Kurulumdan sonra:

1. `mdorm urun-teknik tohumla --kuru` ile sayıyı görün (52 satır, 4 ürün), sonra `--kuru` olmadan çalıştırın. Yeniden çalıştırmak güvenlidir: var olan anahtara dokunmaz.
2. Ana veri > Üretim ekranında "Ürün teknik bilgisi (4 ürün)" bağlantısı ve `/urun-teknik` sayfası görünür. Her ürünün altında "Asıl ürün kaydı: var/yok" yazar; dört kodun asıl kayıtta olup olmadığı buradan doğrulanır.
