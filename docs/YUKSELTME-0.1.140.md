# MDORM 0.1.140.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Nexus'a ve Logo'ya yazma yoktur. Yeni göç yoktur. Head `0063_nexus_damga` durur. 0001–0063 baytları 0.1.139 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon, e-posta ve ham Nexus `aday_anahtari` veritabanına, loga, standart çıktıya ve HTTP yanıtına girmez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-139-1 | `liste` hücresinin her parçası kod kuralıyla taranır. Biri tutarsa hücrenin tamamı belirteçlenir, satır düşmez. `tamsayi` 10 haneden uzunsa pencere bakar; 13 haneden uzunsa belirteçlenir. `12` ve `100000` açık kalır. `MDORM_NEXUS_ACIK_AD=0` bu iki rolü de kapatır. |
| N-139-1 | Metin: Türkiye telefon kalıbı, herhangi bir ülkenin IBAN'ı (ISO 13616), virgül veya eğik çizgiyle birleşen rakam dizisi ve yalnız rakamdan oluşan 13–19 haneli hücre belirteçlenir. Ölçü adları açık kalır. |
| N-139-2 | Kullanıcı ACE'si yalnız okuma hakkı varsa sahip sayılır. Yalnız Write, Delete veya `2` reddedilir. |
| N-139-3 | Kısmi yazım cümlesi bir kez basılır. Sarmalayıcı, CLI'nin aynı satırını tekrarlamaz. |
| N-139-4 | `paket.json` yoksa `uyari butunluk atlandi`. Listelenip bulunamayan dosya `Dosya pakette yok`. Boş `bicim_surumu` reddedilir. |
| N-139-5 | `python -m mdorm nexus anahtar-hex --dosya <eski>` ham anahtarı hex yazar. `python -m mdorm nexus anahtar-parmak --kurulum <kok> --yaz` kısa HMAC'i `secrets/nexus-maske.parmak` dosyasına koyar. Sonra anahtar değişirse yükleme `uyari anahtar_parmak 1` der. |

0.1.139 düzeltmeleri durur: resmi biçim 1.0 ve 1.1, C/N/M anahtarları, kod penceresi, yabancı Allow ACE, ölçü adı.

## Biçim

Desteklenen `bicim_surumu`: 1.0, 1.1 ve sonraki 1.x. Büyük sürüm 2 durur. Boş sürüm durur. D7 alanları `yoksay` durur.

`party_company_link.rol` resmi listesi `musteri | satici | ikisi | bos`. Örnek paketlerdeki `diger` değeri ENUM olarak bir satır düşürür. Enum'a sessizce eklenmedi. Nexus'a bildirilir: ya veri düzelir ya da değer biçime yazılır.

## Görüntü

Pencere kuralı meşru kodun bir kısmını da `MASKE-` yapar. Satır durur, kodun kendisi görünmez. Çevrimdışı ölçüm (0.1.139 notu): EAN-13 yaklaşık %36, 18 haneli SAP yaklaşık %62, dört sayılı ölçü adı yaklaşık %36, `ddd.dd.dddd.ddd` hesap kodu yaklaşık %28. Bu bir ret değildir.

## Anahtar

`secrets/nexus-maske.key` hex veya base64 metindir. 0.1.135–0.1.137 ham dosyası, baytları tesadüfen hex veya base64 alfabesine düşerse 0.1.139'dan beri metin olarak çözülür ve belirteç 0.1.137'den farklı olur. Otomatik ham algılama yoktur. Dönüşüm bir kez çalıştırılır. 0.1.141 çıktıyı `--cikti` ile başka dosyaya yazar; kaynak dosyanın üstüne `>` yönlendirmesi yapılmaz. Windows PowerShell 5.1 `>` UTF-16 yazar.

```
python -m mdorm nexus anahtar-hex --dosya secrets\nexus-maske.key --cikti secrets\nexus-maske.hex
python -m mdorm nexus anahtar-parmak --kurulum C:\MDORM-DEV --yaz
```

Parmak anahtarın kendisi değildir. Kayıt yokken yükleme susar. Kayıt varken anahtar değişirse uyarır, yüklemeyi kesmez.

## Sınama

Resmi ağaç, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`: 601 geçti, 3 atlandı, 604 toplandı. Çıkış 0. Atlanan sınamalar: `tests/test_rabbit_lab.py`, `tests/test_dosya_acl.py::test_yukseltilmis_oturum_bilet_yazar` ve `test_w1_dacl_sacl_tasimaz` canlı çağrısı (Linux; Windows'ta koşmalıdır).

## Windows

`Protect-MdrmPrivateFile` erişim listesini `GetAccessControl(..., 'Access')` ve `SetAccessControl` ile yazar. Denetim listesi (SACL) geri yazılmaz; yükseltilmemiş oturumda `SeSecurityPrivilege` gerekmez. Sahip ayrı ve yalnız değişmesi gerekiyorsa yazılır. Aynı dosyada ikinci çağrı da düşmez.

Var olan salt okunur sır dosyası `replace_private` ile değişir: geçici dosya korunur, silme hakkı açılır, `os.replace` aynı ada taşır. Taşıma bitince baytlar geri okunur. Eski içerik duruyorsa hata döner; sessiz başarı yoktur. Yükseltme sınaması belirteci `whoami /groups` ile okur. `OpenProcessToken` tutamacı kullanılmaz.

Nexus CLI standart çıktıyı UTF-8 açar (`errors=replace`). cp1252 konsolda `ı` süreci düşürmez. Sarmalayıcı `PYTHONUTF8=1` verir.

`basliklar`, `kuru` ile aynı ayracı kullanır. Eşleme yoksa başlık satırında yalnız `;` varsa ayraç odur.

Sınama bileti `var\karar.bilet` değildir. Her süreç kendi geçici dizinine yazar.

NTFS'te kip (`chmod 0600`) gizlilik sayılmaz. Windows sınaması oturum SID'i ve ACL bakar. POSIX `0600` ve üst dizin kipi durur.

## Yapılmayan

Bu Linux ortamında yükseltilmemiş Windows oturumunda `Protect-MdrmPrivateFile` iki kez koşturulmadı. Betik metni SACL taşımadığını doğrular; canlı çağrı Windows'ta kalır. `test_yukseltilmis_oturum_bilet_yazar` Linux'ta atlanır. Windows PowerShell 5.1 burada yoktur. Düz 9 haneli sayı hâlâ açık kalır.
