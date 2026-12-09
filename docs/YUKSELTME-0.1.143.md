# MDORM 0.1.143.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Yeni göç yoktur. Head `0063_nexus_damga` durur. 0001–0063 baytları 0.1.142 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon ve e-posta veritabanına, loga ve HTTP yanıtına girmez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| L-143-1 | Tutar kalıbı solda rakam, nokta veya virgüle yapışmaz; sağda rakam sürmez. Kimliğe bitişik tutar kuyruğu kimliği silmez. Ayrı yazılmış tutar açık kalır. |
| L-143-2 | `+` ile başlayan 10–15 haneli E.164 ve tireli uluslararası telefon `metin` ve `liste` içinde belirteçlenir. 8–9 haneli `+` sayı açık kalır. |
| L-143-3 | Çıplak 10 hane yalnız `5` ile başlarsa telefon sayılır. `2`–`4` ile başlayan çıplak sayı ve `0` öneksiz parça kodu açık kalır. 16 hane, dört grubun ayıracı aynıysa kapanır; karışık tarih aralığı kapanmaz. |
| L-143-4 | Tutar kalıbının sol sınırı uzun `123.123.123` dizisini doğrusal tarar. |
| L-143-5 | Fikstür arşivleri ve belirtim başlığı genel yola ve role çekildi. Tarama metin dosyası ile tar, gz ve zip üyelerine bakar. |

0.1.142 düzeltmeleri durur: sınırlı telefon ayıracı, `anahtar-hex` kodlama reddi, `--ustune-yaz`, 16 hane, tutar metni, `O_BINARY`.

## Ölçüm

200 VKN, 200 TCKN ve 200 IBAN, beş bitişik tutar biçimi, `kod` / `metin` / `liste` / `tamsayi`: ham kalan 0. Ayrı tutar korpusu ham kalır.

Metin, 200 değer: `45` ile başlayan 10 hane %10 belirteç (pencere). Tarih aralığı %50. İki 8 hane %60. `yyyy-mm-dd-` artı 8 hane %57. `1500 2000 3000 4000` biçimi %100 (karttan ayrılmaz). E.164 örnekleri %100 belirteç.

`123.` tekrarı 4090 karakter: 0,002 s.

## Sınama

Resmi ağaç, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`: 622 geçti, 3 atlandı, 625 toplandı. Çıkış 0. Atlanan sınamalar: `tests/test_rabbit_lab.py`, `tests/test_dosya_acl.py::test_yukseltilmis_oturum_bilet_yazar` ve `test_w1_dacl_sacl_tasimaz` canlı çağrısı (Linux; Windows'ta koşmalıdır).

Bu Linux ortamında yükseltilmemiş Windows oturumu yoktur.
