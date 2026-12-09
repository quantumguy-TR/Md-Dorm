# MDORM 0.1.124.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. 0001–0049 göç baytları değişmedi. Yeni göç `0050_kart_ad`. Head budur.

0.1.123 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Y-123 ve O-123

| Madde | Sonuç |
| --- | --- |
| Y-123-1 | `party_a = party_b` kartı reddedilir. Aktivasyon tarafı kartta adı geçen Koyuncu olmayan taraftır. `grup_ici` işaretli taraf karşı taraftır ve ters sırada da aktivasyon tarafı olmaz. Kartta adı geçmeyen taraf `BAGLA`, `YENI` veya atomik bağlamayla aktifleşmez. `BAGLA` testi `(K, M)` kartı kullanır. |
| O-123-1 | Bozuk webhook ucu `aktiflesti` dağıtımını geri almaz. Sağlam ucun `olay_teslim` kaydı durur ve ona yeniden gönderilmez. Olay durumu yalnız bütün uçlar başarılı olunca `GONDERILDI` olur. |
| O-123-2 | Onaysız kartla CLM onayı `BAGLANDI` dönmez. `409 KART` döner, taraf aday kalır. Kart onaylandıktan sonra aynı aday bağlanıp aktifleşir. |
| O-123-3 | `mdorm_party_yasam_esle` ve `mdorm_party_onayci_kilit` üzerinde `PUBLIC` icra 0050'de kapatılır. İniş bu hakkı geri açmaz. |
| O-123-4 | `aktiflesti` dışındaki olay `OLU` olunca aktörün işletim rolü ve gerekçe metni aranır. Gerekçe `olay_durum_iz` satırına yazılır. `guncellendi` gövdesi `party_id` metni olmadan kuyruğa girmez. |

## Windows

Yeni PowerShell betiği yoktur. `chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur. Yerinde yükseltme `02_grant_app.sql` dosyasını yeniden uygular. Elle `GRANT` veya `REVOKE` yoktur.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 506 geçti, 0 kaldı, 0 hata, 1 atlandı, 507 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme kayıtlı bir zamanlanmış görev değildir. 0040'a inince `altin_yasam` DELETE biti ve `party.approved_by` sütun UPDATE'i sevk edilmiş 0045 inişinden kalır. Ayırma `party.status` değerini `AKTIF` yazabilir. Yaşam pasif kalır. O-116-1…4 kapanmadı. `GeriYukle-Kopya.ps1` kopya aracıdır.
