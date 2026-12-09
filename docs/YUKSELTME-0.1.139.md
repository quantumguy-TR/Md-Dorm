# MDORM 0.1.139.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Nexus'a ve Logo'ya yazma yoktur. Yeni göç yoktur. Head `0063_nexus_damga` durur. 0001–0063 baytları 0.1.138 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon, e-posta, kişi adı, unvan ve ham Nexus `aday_anahtari` veritabanına, loga, standart çıktıya ve HTTP yanıtına girmez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-138-1 | Eşleme resmi biçim 1.0 ve 1.1 sütun listesinden kurulur. 59 dosya, 1.1'de 569 kolon. Uydurma inceleme dosyaları kalktı. D7 dosyaları eşlenir, `yoksay` yazar, satır yazmaz. |
| B-138-2 | `aday_anahtari` önekleri K, U, C, N, M ve `T<firma>-<no>` kabul edilir. |
| B-138-3 | Kod ve metin hücresinde her 10 ve 11 hanelik pencere taranır. Tutan pencere hücreyi belirteçler; satır düşmez. Meşru hesap kodu açık kalır. |
| B-138-4 | Oturum kullanıcısı, SYSTEM ve Administrators dışındaki her Allow ACE reddedilir. Yazma, ChangePermissions, TakeOwnership, Delete ve sayısal GENERIC_ALL / GENERIC_WRITE açar. Deny açmaz. `Protect-MdrmPrivateFile` DACL'i baştan kurar. |
| B-138-5 | Metin taraması harf dizisini ayraç saymaz ve dokuz hanelik sezgiyi kullanmaz. `deger` ve `deger_2` metindir. |
| N-138-1 | Base64 alfabesinin tamamı okunur. Okunamayan dosya `Maske anahtarı okunamadı.` der. Kısa anahtar `kısa` der. |
| N-138-2 | 0.1.135–0.1.137 ham anahtarı `eski_ham_hex` ile onaltılığa çevrilir: sondaki tek LF düşer, baytlar hex yazılır. Belirteç aynı kalır. |
| N-138-5 | CLI kısmi yazımda `kısmi yazıldı; geri almak için: geri-al --parti <id>` basar. |
| N-138-6 | `paket.json` varken listelenmeyen dosya `uyari paket_disi` sayılır. Eşlemede olmayan CSV `uyari eslenmemis_dosya` sayılır. |

0.1.138 düzeltmeleri durur: B-137-1..4, N-137-1..5, 0.1.100 göç yolu, dört göz sırası, onay kararının geri almada durması.

## Biçim

Desteklenen `bicim_surumu`: 1.0, 1.1 ve aynı büyük sürümün sonraki küçük sürümü (1.2). Büyük sürüm 2 durur: `Biçim sürümü uyumsuz.` Eşleme sürüm 2 iken tanınmayan kolon yüklemeyi kesmez; `uyari kolon` sayılır. Eşleme sürüm 1 (düz hedef) tanınmayan kolonda yine `KOLON` ile durur.

1.1 ek kolonları `karta_ozel_kayit`, `karta_ozel` ve `ana_urun_satiri` eşlemededir. 1.0 paketinde yoktur; boş sayılır. Hesap planı kararı bunlardan türetilmez.

`party_kalite_sorunlari` kodu `sorun_kodu` enumudur: KIMLIK_DENETIM, KIMLIK_YOK, IBAN_DENETIM, HESAP_YOK, HESAP_SINIFI_FARKLI, HESAP_PASIF, BAGLANTISIZ_BAKIYELI. `sorun` serbest metindir. `recete_satir` anahtarı `firma_no` + `logo_logicalref`. `envanter` anahtarı `firma_no` + `tablo`. `party_ortak_numaralar` anahtarı `id_value`. İncelemede tek taraf yeter; boş `aday_b` düşmez.

Şablon `docs/ornek/nexus-esleme-bicim1.json`. Sözlük `docs/ornek/bicim.json` (1.1) ve `docs/ornek/nexus-bicim-1.0.json`. Gerçek paket sunucuda kalır.

## Açık kararlar

D2 açık: Nexus `aday_anahtari` tuzsuz SHA-1 önekidir. MDORM HMAC alanı `aday_ref` ile yeniden anahtarlar. Ham anahtar saklanmaz. D7 açık: `doviz`, `odeme_plani`, `hesap_plani`, `proje`, `satis_elemani`, `hizmet` model `yoksay`. `karta_ozel` bu tartışmanın içindedir. D3 varsayılan açık ad durur; penceresi tutan hücre yine belirteçlenir.

## Anahtar

`secrets/nexus-maske.key` hex veya base64 metindir. 0.1.135–0.1.137 ham bayt dosyası artık okunmaz. Dönüşüm: sondaki tek LF düşülür, kalan baytlar hex yazılır (`mdorm.nexus_maske.eski_ham_hex`). Otomatik ham algılama yoktur; sondaki `0x0a` anahtarın parçası sanılmaz.

## Sınama

Resmi ağaç, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`: 593 geçti, 2 atlandı, 595 toplandı. Çıkış 0. Atlanan sınama `tests/test_dosya_acl.py::test_yukseltilmis_oturum_bilet_yazar` (Linux; Windows'ta koşmalıdır) ve `tests/test_rabbit_lab.py`.

## Yapılmayan

Windows yükseltilmiş ve yükseltilmemiş oturumda gerçek `icacls` / `Get-Acl` bu ortamda koşmaz. `test_yukseltilmis_oturum_bilet_yazar` Linux'ta atlanır. N-138-3 ters rakam özel olarak yeniden kırılmaz.
