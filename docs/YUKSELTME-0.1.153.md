# MDORM 0.1.153.dev0 yükseltme notu

DEV içindir. 0.1.152'den göç yoktur (baş 0072_dogum_hizi).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur, başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`.
2. Kapsam onarımı (veri yazar, ayrı onay ister): önce `python -m mdorm.cli aktarim kapsam-onar --kuru`, sonra `--kuru` olmadan; ardından `audit verify`.

Geri dönüş: başlatıcıyı önceki klasöre çevir. Onarılan kapsamlar geri alınmaz (yedekten dönülür).
