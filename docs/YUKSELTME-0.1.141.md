# MDORM 0.1.141.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Yeni göç yoktur. Head `0063_nexus_damga` durur. 0001–0063 baytları 0.1.140 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon ve e-posta veritabanına, loga ve HTTP yanıtına girmez. Ham maske anahtarı standart çıktıya yazılmaz.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| W-8 | Sır, bilet ve belge dosyaları `os.open` ile `O_BINARY` açılır. Windows metin kipi `\n` yazısını `\r\n` yapmaz. Yazılan bayt geri okunur; eski içerik duruyorsa hata döner. Denetim gevşetilmedi. |
| F-1 | `anahtar-hex` hex anahtarı `--cikti` dosyasına, özel dosya ACL'i ile yazar. Standart çıktıya basmaz. `--cikti` ile `--dosya` aynı yola işaret ederse reddeder. Girdi zaten hex veya base64 ise reddeder. 32 bayttan kısa veya 8 ayrı bayttan az sonuç yazılmaz. |
| F-2 | `secrets/nexus-maske.parmak` bayt olarak okunur. UTF-16, UTF-8 BOM ve ASCII olmayan bayt yüklemeyi düşürmez. Bozuk kayıt `uyari anahtar_parmak 1` basar; içeriği basılmaz. |
| F-3 | `kod`, `metin` ve her `liste` parçası telefon, ülke kodlu `+` telefon, ayraçlı IBAN ve Luhn artı bilinen kart öneki görürse belirteçlenir. Satır düşmez. `120.01.0001`, `MLZ-0001234`, ölçü adı, `12` ve `100000` açık kalır. |
| F-4 | Liste ayıracı kimliği bölerse hücre birleşik de taranır. Parçalar 3–6 hane ve birleşik tam 10 (VKN) veya 11 (TCKN) ise, ya da ayıraç düşünce IBAN tutuyorsa, hücrenin tamamı belirteçlenir. `701,702,703,901,902` dörtten uzun firma listesidir; birleşik 15 hanedir, açık kalır. |
| F-5 | 13–19 hanenin tamamı artık belirteçlenmez. Kart, Luhn tutan ve bilinen önekli (Visa 4 ve 13/16/19, Mastercard 51–55 veya 2221–2720 ve 16, Amex 34/37 ve 15, Discover 6011 veya 65 ve 16) dizidir. Türk tutar kalıbı `123.456.789,12` virgül ve eğik çizgi birleştirmesinden çıkar. |
| F-6 | Örnek komuttaki kullanıcı yolu `C:\MDORM-DEV` oldu. |

0.1.140 düzeltmeleri durur: B-139-1, N-139-2, N-139-3, N-139-4, N-139-8 Linux kısmı, liste ve tamsayı kimliği, CLI UTF-8.

`party_company_link.rol` listesine `diger` eklenmedi. Nexus veri sapması olarak Nexus'a bildirilir. Çıplak 9 haneli dizi açık kalır.

## Anahtar

Ham dosya standart çıktıya yazılmaz ve kaynak yolun üstüne yönlendirilmez. `>` kaynak dosyayı okumadan keser. Windows PowerShell 5.1 `>` UTF-16 yazar; parmak izi dosyası da bu yüzden bayt olarak okunur.

```
python -m mdorm nexus anahtar-hex --dosya secrets\nexus-maske.key --cikti secrets\nexus-maske.hex
python -m mdorm nexus anahtar-parmak --kurulum C:\MDORM-DEV --yaz
```

Hex dosya `anahtar_oku` ile 0.1.137 ham baytına döner. Belirteç aynı kalır. Dosya zaten hex veya base64 ise komut reddeder; ikinci kodlama başka anahtar üretirdi.

## Görüntü

0.1.140, 13–19 haneli her diziyi belirteçliyordu. Çevrimdışı ölçüm, 2000 üretilmiş değer, 0.1.139 sonra 0.1.140:

| Hücre | 0.1.139 | 0.1.140 |
| --- | --- | --- |
| metin, EAN-13 | %36 | %100 |
| metin, 18 haneli SAP | %58–65 | %100 |
| metin, 10 hane | %11 | %19 |
| metin, `123.456.789,12 TL` | %0 | %19 |
| tamsayi, 10–12 hane | %0 | %19 |
| tamsayi, 13–19 hane | %0 | %100 |
| liste, EAN-13 | %0 | %100 |

Aynı EAN-13 bir `kod` sütununda %36 idi; pencere kuralı. 0.1.141 liste parçasına kod kuralını uygular. Metinde 13–19 hane yalnız Luhn ve bilinen kart öneki birlikte tutarsa kapanır. Yalnız Luhn, EAN-13'ün tamamını kapatırdı. Tutar kalıbı birleştirilmez. Resmi örneklerde belirteçlenen hücre 0.1.139 ile aynıdır: 363 / 366.

10–12 haneli tamsayının yaklaşık %19'u geçerli VKN veya TCKN penceresidir. Bu, B-139-1 ile durur.

## Sınama

Resmi ağaç, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`: 607 geçti, 3 atlandı, 610 toplandı. Çıkış 0. Atlanan sınamalar: `tests/test_rabbit_lab.py`, `tests/test_dosya_acl.py::test_yukseltilmis_oturum_bilet_yazar` ve `test_w1_dacl_sacl_tasimaz` canlı çağrısı (Linux; Windows'ta koşmalıdır).

## Windows

Bu Linux ortamında yükseltilmemiş Windows oturumunda `replace_private` ve `Protect-MdrmPrivateFile` canlı koşmadı. `test_yukseltilmis_oturum_bilet_yazar` ve `test_w1_dacl_sacl_tasimaz` canlı çağrısı Linux'ta atlanır. Windows PowerShell 5.1 burada yoktur. `O_BINARY` yazısı her iki işletim sisteminde de bayt karşılaştırmasıyla sınanır; Windows CRT kanıtı bu ortamda yoktur.
