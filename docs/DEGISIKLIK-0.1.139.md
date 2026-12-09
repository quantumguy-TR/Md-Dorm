# MDORM 0.1.139.dev0 değişiklik notu

DEV paketidir. Kabul tutanağı değildir. Head `0063_nexus_damga`. Yeni SQL göçü yoktur.

Nexus biçim 1.0 ve 1.1 aynı eşlemeyle okunur. Sözlük resmi sütun listesinden üretilir: 59 dosya, 1.0'da 565 kolon, 1.1'de 569 kolon. D7 alanları eşlenir ve yazılmaz.

`aday_anahtari` C, N ve M öneklerini kabul eder. Kod ve metin hücresinde sağlama tutan 10/11 hanelik pencere belirteçlenir. Ölçü adı harf ayıracı yüzünden düşmez. Sır dosyasında yabancı SID'nin Allow ACE'si, hakkı okuma olmasa da reddedilir. Base64 anahtar okunur. Eski ham anahtar hex'e çevrilerek aynı belirteci korur.

Sınama, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`: 593 geçti, 2 atlandı, 595 toplandı. Çıkış 0.
