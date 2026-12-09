# MDORM 0.1.91.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.90 durur. Yeni göç dosyası yoktur.

- Geri, manifestoyu kendi üzerine kopyalamaz. Eski yetki dosyası işaret satırı olmadan okunur. `0.1.1.dev0` önceki canlı kabul edilir.
- Manifesto yalnız geri alma eşitlemesi veya Tamamla kaplaması bittikten sonra yazılır. Başarısız Geri yerinde bayrağını silmez.
- Kurtar, sağlık 200 ve beklenen sürüm gelmezse `KALDI` ve çıkış 1 verir.
- Geri varsayılan yedek `backup\yerinde-onceki-yedek.json` kaydıdır. Bu kesitte resmi dosya `db-20261117040042.dump.aes`.
- Windows tekerlek deposuna `tzdata` ve `colorama` eklendi. Tamamla başarıda `kaplama-kok.txt` silinir. Onkontrol düşünce manifesto değişmez.
