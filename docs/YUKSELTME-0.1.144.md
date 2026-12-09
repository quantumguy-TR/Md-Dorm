# MDORM 0.1.144.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Yeni göç yoktur. Head `0063_nexus_damga` durur. 0001–0063 baytları 0.1.143 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon ve e-posta veritabanına, loga ve HTTP yanıtına girmez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| L-144-1 | Dış fikstür arşivinin içindeki eski paketler de tarandı ve profil yolu genel yola çekildi. Tarama beş iç içe arşive iner. |
| L-144-2 | `(2xx) …` sabit hat `metin`, `liste` ve `kod` içinde belirteçlenir. Boşluklu, tireli ve çıplak `2`–`4` ile başlayan 10 hane yalnız kolon adı veya komşu metin `tel`, `telefon`, `gsm`, `cep`, `phone`, `faks` veya `fax` diyorsa kapanır. Bağlam yoksa parça kodu açık kalır. |
| L-144-3 | Tireli `+` numara yalnız toplam 9–15 haneyse telefon sayılır. `+1-2-3` ve ölçü/tarih örnekleri açık kalır. |
| L-144-4 | Karışık hücre süresi tavanı 0,5 saniyedir. |
| L-144-5 | Düz metin ve iç içe arşivlerde özel IPv4 kalmadı. Yerine `192.0.2.0/24` belgeleme aralığı yazıldı. Tarama derinlik 5 ve 20 MiB sınırlıdır. |
| L-144-6 | IBAN önüne tek harf yapışık olsa da sağlama tutarsa belirteçlenir. `00 49 151 …` biçimi `+` ile aynı sayılır. |

0.1.143 düzeltmeleri durur: tutar sınırı kimliği silmez, E.164, 16 hane, `O_BINARY`.

## Bilinen boşluk

Bağlam sözcüğü olmayan `212 555 12 34`, `212-555-12-34` ve çıplak `2125551234` açık kalır. Bunlar parça kodundan ayrılamaz. Parantezli biçim ve `0` / `90` önekli sabit hat bağlam istemez.

## Sınama

Resmi ağaç, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`: 625 geçti, 3 atlandı, 628 toplandı. Çıkış 0. Atlanan sınamalar: `tests/test_rabbit_lab.py`, `tests/test_dosya_acl.py::test_yukseltilmis_oturum_bilet_yazar` ve `test_w1_dacl_sacl_tasimaz` canlı çağrısı (Linux; Windows'ta koşmalıdır).

Bu Linux ortamında yükseltilmemiş Windows oturumu yoktur.
