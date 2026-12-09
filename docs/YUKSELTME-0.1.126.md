# MDORM 0.1.126.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0052_aktivasyon_kilit`. Head budur. 0.1.100 ve 0.1.125 üzerinden `alembic upgrade head` bu göçe çıkar. 0.1.125 durur.

`0051_up.sql` ve `0051_down.sql` bu sürümde düzeltildi. 0001–0050 baytları değişmedi. Özet `tests/fixtures/goc-sha-0.1.126.sha256`.

## O-125 ve O-120

| Madde | Sonuç |
| --- | --- |
| O-125-1 | `0051_down` artık `party` üzerinde `UPDATE` vermez ve iki tetik işlevine `PUBLIC` icra açmaz. İniş, kopyalanan işlev gövdesini varsayılan hakla yeniden kurar. `test_acl_yukari_asagi_yukari` başta ve `0051`e inip yeniden başa çıkınca işlev ve ilişki ACL metnini eşit bekler. |
| O-125-2 | `test_goc_0038_ve_0032_fark_sifir` `proacl` ve `relacl` metnini maskesiz karşılaştırır. |
| O-125-3 | `mdorm_app` `aktivasyon_party_id` ve `aktivasyon_aday_id` değerini değiştiremez. Tetik `aktivasyon yazilamaz` döner. Aynı kart kimliği `409 CELISKI` döner. |
| O-120-1 | OIDC varsayılan kapalıdır. Sağlayıcı, hedef kitle, JWKS ve istemci kimliği yoksa açılış durur. JWKS yalnız `https` adresinden, yönlendirme izlemeden okunur. İstemci sırrı belirteç doğrulaması için zorunlu değildir. `azp` varsa yapılandırılan istemciyle aynı olmalıdır. Yetkilendirme kodu akışı yoktur. |

## İz

53 kimlik durur. Kabul iddiası yoktur. `MDM-F-004` ve `MDM-N-007` davranış testi kazandı. `MDM-I-004`, `MDM-I-008`, `MDM-I-012` ve `MDM-N-008` fail-closed oldu. Ayrıntı `traceability/durum.json`.

## Beklenti sınırı

Test beklentisi gevşetilmedi. `test_kart_tek_taraf` aktivasyon sütununu sahip bağlantısıyla kurar. Uygulama rolünün yazması hâlâ reddedilir.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_ALLOW_SYNTHETIC_OIDC`, `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`, `MDORM_EXTERNAL_LIVE_CALLS`, `MDORM_LOGO_WRITE_ENABLED`.

## Bu konaktaki test

PostgreSQL 16. Suite açılan zip, `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 516 geçti, 0 kaldı, 0 hata, 1 atlandı, 517 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`. RabbitMQ laboratuvarı yok.

## Kapalı kalanlar

| Karar | Kimlik |
| --- | --- |
| Alan kartı eki | MDM-F-001, MDM-F-018 |
| Canlı Logo, ERP ve 59b | MDM-F-003, MDM-I-003 |
| GS1 şirket öneki | MDM-F-005 |
| Kategori ağacı | MDM-F-006 |
| UN sınıf listesi | MDM-F-007 |
| 12b JVO | MDM-F-008, MDM-F-009 |
| Tam DMN | MDM-F-011 |
| Güven parametresi | MDM-F-012, MDM-F-027, MDM-I-015 |
| SLA süresi | MDM-F-014 |
| PoC-1 e-fatura listesi | MDM-F-015 |
| Teyitli etkinleştirme metni | MDM-F-019 |
| Saklama süresi | MDM-F-022 |
| Sınıf maske kataloğu | MDM-F-023 |
| 12b Logo şablonu | MDM-F-028 |
| 42c tür ve 1.844 taslak | MDM-F-029 |
| A/B/T hüküm derlemesi | MDM-F-033 |
| WP-06 madde metni | MDM-F-036 |
| RabbitMQ kurulumu | MDM-I-001, MDM-I-014 |
| CRM çakışma kuralı | MDM-I-004 |
| WP-08 bağlayıcı kararı | MDM-I-008, MDM-I-012 |
| Dolu kural kütüphanesi | MDM-I-018 |
| İK pozisyon senkronu | MDM-N-004 |
| PROD kapasite kabulü | MDM-N-008 |
| Canlı SIEM | MDM-N-013 |
| 12 ay şema desteği | MDM-N-014 |
| PROD promosyonu | MDM-N-020 |
| MERNİS, MERSİS, KPS, Apivom | dış kapı, sözleşme yok |
| OIDC yetkilendirme kodu ve claim sözleşmesi (A-03) | position_code, roles, sektor, firma belirteçte yoksa oturum açılmaz |
