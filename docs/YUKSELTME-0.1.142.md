# MDORM 0.1.142.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Canlı çağrı yoktur. Yeni göç yoktur. Head `0063_nexus_damga` durur. 0001–0063 baytları 0.1.141 ile aynıdır.

Yalnız maskeli kopya DEV veritabanına girer. Ham VKN, TCKN, MERSİS, IBAN, telefon ve e-posta veritabanına, loga ve HTTP yanıtına girmez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| W-142-1 | `yerinde_geri` sınaması `psql` ortamına çağıran sürecin ortamını da verir. `SYSTEMROOT` düşmez. `_run`, hata kuyruğu boşsa veya yalnız `psql: error:` ise çıkış kodunu ve komut adını mesaja ekler. SQL ve parola eklenmez. |
| W-142-2 | Var olan dosya ACL sınaması `_sahip_ata` ve `_current_user_sid` çağrılarını taklit eder. Üretimdeki sahip ataması durur. |
| W-142-3 | DPAPI sınaması aynı yola ikinci kez yazmadan önce Windows'ta `allow_replace` açar. `(R)` dosyası `write_bytes` ile delinmez. |
| W-142-4 | `Protect-MdrmPrivateFile` sınaması sanal ortam başlatıcısının yanına `pyvenv.cfg` koyar. Yoksa taban `python.exe` kopyalanır. |
| W-142-5 | Hücre tavanı sınamasının süresi 15 saniyedir. İki saniye Windows'ta süreç açılışını kesiyordu. ACL okuma yolu değişmedi. |
| W-142-6 | `_dokum` `pg_dump` için önce `PGBIN` tam yolunu kullanır. PATH zorunlu değildir. |
| W-142-10 | `test_b137_3` Windows'ta `powershell` arar. `/usr/bin/pwsh` yolu Windows'ta denenmez. `Nexus-Aktar-MDORM.ps1` çıktıyı BOM'suz UTF-8 yazar. |
| L-142-1 | Telefon ayıracı `{0,3}` ile sınırlı. 4090 ayıraç 0,01 saniyenin altında. |
| L-142-2 | UTF-16 ve UTF-8 BOM hex dosyası `anahtar-hex` ile yeniden kodlanmaz. `anahtar_oku` bu metni çözer. |
| L-142-3 | `--cikti` var olan dosyanın üstüne yazmaz. `--ustune-yaz` gerekir. Aynı yol yine reddedilir. |
| L-142-4 | Tam 16 hane ve dörderli grup `kod`, `metin`, `liste`, `tamsayi` içinde belirteçlenir. 14 haneli Diners ve 15 haneli Amex Luhn ile kapanır. EAN-13 ve 18 haneli SAP açık kalır. |
| L-142-5 | Türk tutarı pencereden ve telefon kalıbından çıkar. `kod` rolünde çıplak 10 haneli `5xx` telefon sayılmaz; ayıraç veya `0`/`90` öneki gerekir. |
| L-142-6 | IBAN soneki ülke uzunluğuyla kesilir. Kart ayıracına nokta, alt çizgi ve bölü girer. Sabit hat ve `0049` / `(+49)` telefonu kapanır. |
| L-142-7 | Yazma kökü `USERPROFILE` veya `-YazmaKoku`. Örnek yol `C:\MDORM-DEV`. |

0.1.141 düzeltmeleri durur: `O_BINARY` ve geri okuma, `anahtar-hex --cikti`, bozuk parmak, telefon, kart ve bölünmüş kimlik.

`party_company_link.rol` listesine `diger` eklenmedi. Çıplak 9 haneli dizi açık kalır.

## Sınama

Resmi ağaç, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`: 618 geçti, 3 atlandı, 621 toplandı. Çıkış 0. Atlanan sınamalar: `tests/test_rabbit_lab.py`, `tests/test_dosya_acl.py::test_yukseltilmis_oturum_bilet_yazar` ve `test_w1_dacl_sacl_tasimaz` canlı çağrısı (Linux; Windows'ta koşmalıdır).

Ayıraç taraması, `tasiyan_mi`: 1000 tire 0,001 s, 3000 tire 0,002 s, 4090 tire 0,003 s. `_v2_yaz` 4000 tire: metin 0,004 s, kod 0,003 s, liste 0,006 s. `yukle --kuru` aynı hücrede 2 saniyenin altında.

Bu Linux ortamında yükseltilmemiş Windows oturumu yoktur. `test_yukseltilmis_oturum_bilet_yazar` ve `test_w1_dacl_sacl_tasimaz` canlı çağrısı burada atlanır. Windows PowerShell 5.1 burada yoktur.
