# MDORM 0.1.172.dev0 yükseltme notu

DEV içindir. Göç 0082_maliyet_tasarim (yeni tablo `maliyet_tasarim`, yalnız eklenir). 0.1.171 kurulu olmalıdır. Belirteç dosyası ve ortam değişkenleri aynı kalır.

Kurulum ve geri dönüş önceki sürümlerle aynıdır. Geri dönüşte 0082_down tabloyu siler; başka tabloya dokunmaz.

Kurulumdan sonra:

1. `mdorm maliyet tohumla --kuru` ile katalog sayısını görün (85 satır), sonra `--kuru` olmadan çalıştırın. Yeniden çalıştırmak güvenlidir: var olan koda dokunmaz.
2. Ana veri > Maliyet ekranında "Tasarım satırı" sütunu (Canlı Maliyet 33, Fiyatlama Ağacı 12) ve `/maliyet-tasarim` sayfası görünür.
