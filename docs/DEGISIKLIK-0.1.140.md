# MDORM 0.1.140.dev0 değişiklik notu

DEV paketidir. Kabul tutanağı değildir. Head `0063_nexus_damga`. Yeni SQL göçü yoktur.

`liste` ve uzun `tamsayi` hücrelerindeki kimlik belirteçlenir. Satır düşmez. Meşru liste ve kısa sayaç açık kalır. Telefon, yabancı IBAN ve virgül veya eğik çizgiyle bölünmüş kimlik de belirteçlenir. Ölçü adı açık kalır.

Kullanıcının okumasız ACE'si sır dosyasını açmaz. Kısmi yazım cümlesi bir kez basılır. Paket özeti yoksa uyarı vardır. Eksik dosya `Dosya pakette yok` der. Boş biçim sürümü reddedilir.

Eski ham anahtar `python -m mdorm nexus anahtar-hex --dosya` ile hex'e çevrilir. Parmak izi `anahtar-parmak --yaz` ile saklanır.

`rol = diger` enum'a eklenmedi. Nexus veri sapmasıdır.

Sır dosyasının erişim listesi SACL taşımadan yazılır. Var olan salt okunur dosyanın üzerine yazmak eski baytı bırakırsa hata döner. Başlık komutu noktalı virgülü görür. CLI çıktısı UTF-8'dir. Sınama bileti süreç başına geçici dizindedir. Yükseltme sınaması belirteci whoami ile okur.

Sınama, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`: 601 geçti, 3 atlandı, 604 toplandı. Çıkış 0.
