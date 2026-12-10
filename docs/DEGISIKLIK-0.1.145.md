# MDORM 0.1.145.dev0 değişiklik notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Bu sürümden itibaren geliştirme yalnız Claude ile yapılır; kaynağın kaydı `quantumguy-TR/md-dorm` deposudur.

## Değişenler

| Konu | Sonuç |
| --- | --- |
| Nexus kural sorgusu | `SVC_NEXUS` servis kimliği `decide` çağrısında artık okuma engeline takılmaz. Uçtan uca test bunu gölge kipte ve ateşlenen kuralla doğrular. |
| Kalite puanı | Bir boyut `olculmedi` gelebilir. Puan ölçülen boyutlar üzerinden hesaplanır; yanıtta `olculen_boyut`, `toplam_boyut`, `olculmeyen`, `tam_olcum` döner. Hiçbir boyut ölçülmemişse puan üretilmez. |
| Nexus rol listesi | `diger` rolü eklendi (rolsüz aday). |
| Referans değeri teyidi | `configurable_value.teyit` sütunu (göç 0064). Teyitsiz değer listede görünür, katalog denetiminde kesin sayılmaz (`KATALOG_TEYITSIZ`). |
| Nexus dosya türleri | hizmet, hesap_plani, doviz, odeme_plani, proje ara tabloya yazılır. satis_elemani ve `envanter.csv` yazılmaz. |
| Kalite sorunu | `party_kalite_sorunlari.csv` satırları `kalite_sorunu` durumuyla tutulur ve adayına bağlanır (göç 0065). |
| Anahtar sürümü | `paket.json` içindeki `anahtar_surumu` partiye yazılır. Farklı sürümlü parti yüklüyken yeni paket yazılmaz. Alan yoksa sürüm 0 sayılır (göç 0065). |
| Unvan benzerliği | Ön eleme veritabanında yapılır (pg_trgm, GiST dizini, göç 0066). Skorun anlamı değişmedi. |
| Parola girişi | DEV dışı ortamda HTTPS üzerinden parola girişi OIDC olmadan açılır. OIDC alanlarından biri verilmişse eski kurallar aranır. |
| Paket kimliği | `PAKET-COMMIT.txt` kaldırıldı. Kaynağın kimliği depo commit'idir. |

## Göç

Head `0066_unvan_gist`. 0001–0063 baytları 0.1.144 ile aynıdır. Yeni: 0064, 0065, 0066.

## Sınama

Linux, PostgreSQL 16 ICU tr-TR: 590 geçti, 57 atlandı, 1 düştü. Düşen sınama PowerShell 7 ister. Atlananların çoğu Windows'a özgüdür. Windows betikleri bu sürümde çalıştırılmadı.
