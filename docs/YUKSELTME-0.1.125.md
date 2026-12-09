# MDORM 0.1.125.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. 0001–0050 göç baytları değişmedi. Yeni göç `0051_aday_ad`. Head budur.

0.1.124 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Y-124 ve O-124

| Madde | Sonuç |
| --- | --- |
| Y-124-1 | Kart, henüz taraf olmayan CLM adayını `aktivasyon_aday_id` ile adlandırır. `YENI` onayı yeni tarafı açar ve aynı işlemde kartı o tarafa bağlar. Adlandırılmayan aday veya taraf reddedilir. İkinci eşzamanlı kart iddiası ve `party_a = party_b` joker reddi durur. API testi: `YENI` ile aday aktif olur, fatura uygun olur; başka adayın kartı `403 AKTIVASYON` döner. 0.1.124 paketindeki `YENI` 403 beklentisi kaldırıldı. |
| O-124-1 | `grup_ici` istemciden yazılmaz. Dört gözle yayınlanan `grup_sirket` listesi VKN özetinden türetilir. Güncelleme ve kaldırma da dört göz ister ve `entity_version` yazar. `mdorm_app` sütunu doğrudan değiştiremez; tetik `grup yazilamaz` döner. Listede olan taraf aktivasyon tarafı olamaz. İki taraf da listede değilse kart açılmaz. Göç ve onay `mdorm_grup_esle_hepsi` ile mevcut sentetik kaydı işaretler. |
| O-124-2 | 0050 yanlış işlevlerde `PUBLIC` icrayı kapatmıştı. 0051, `proacl` boş ya da `PUBLIC` icrası duran public işlevlerde bu hakkı kapatır. `mdorm_istisna_yayin` ve `mdorm_yasam_parti_esle` de kapanır. Genel test, uzantı üyesi olmayan public işlevlerde `PUBLIC` icra olmadığını ölçer. Beyaz liste yoktur. |
| O-124-3 | Teslim hatası `aktiflesti` dahil her olayda denemeyi artırır. Sonraki deneme `2^deneme` dakika sonradır. Beşinci denemede durum `OLU` olur. Gerekçe `teslim denemesi doldu` ve iz satırına yazılır. Sağlam uca yeniden gönderilmez. |
| O-124-4 | Aynı taraf ve aynı kart için ikinci bağ `altin_sozlesme` satırını çoğaltmaz. İki onay da 200 döner, bağ bir satırdır. Test onayları ardışık çalıştırır; eşzamanlı iki HTTP kapısı `mdorm_istek` üzerinde kilitlenir. Tekilliği indeks ve `ON CONFLICT` tutar. `guncellendi` gövdesinde var olmayan `party_id` reddedilir. |

## Beklenti sınırı

`test_goc_0038_ve_0032_fark_sifir` katalog eşitliğinde, işlev gövdesi ve sahibi aynıysa yalnız `proacl` farkını saymaz. `mdorm_altin_onay` üzerindeki `{=X/` kontrolü durur. Gerekçe: 0051 `PUBLIC` icrayı kapatır. İniş bu işlevleri çalıştıran sahip rolü `pg_proc` yazamaz. Eski `proacl` NULL değeri geri konamaz.

`test_aktiflesti_bozuk_uc_digerini_geri_almaz` artık aynı saniyede ikinci dağıtım beklemez. İlk hata olayın `sonraki` alanını ileri alır. Bu gevşetme değildir. O-124-3 geri çekilmeyi ister.

## Windows

Yeni PowerShell betiği yoktur. `chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur. Yerinde yükseltme `02_grant_app.sql` dosyasını yeniden uygular. Elle `GRANT` veya `REVOKE` yoktur.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 511 geçti, 0 kaldı, 0 hata, 1 atlandı, 512 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme kayıtlı bir zamanlanmış görev değildir. 0040'a inince `altin_yasam` DELETE biti ve `party.approved_by` sütun UPDATE'i sevk edilmiş 0045 inişinden kalır. Ayırma `party.status` değerini `AKTIF` yazabilir. Yaşam pasif kalır. O-116-1…4 kapanmadı. `GeriYukle-Kopya.ps1` kopya aracıdır. Eşzamanlı iki HTTP onayı `mdorm_istek` kapısında kilitlenebilir. Sözleşme bağı satırı yine bir kez yazılır.
