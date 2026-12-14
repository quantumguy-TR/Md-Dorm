# MDORM 0.1.172.dev0 değişiklikleri

Ana veri > Maliyet ekranına maliyet tasarımı eklendi. Kaynak: "Grup Maliyet Tekniği ve Kontrol Yapısı Tasarımı: Canlı + Öngörücü Maliyet" (not 71, 5 Kasım 2026) ve Satış Fiyat Bileşenleri formülü (not 73 S2.2).

- Göç 0082: `maliyet_tasarim` kataloğu (kod + sürüm; tür KATMAN, SAPMA, FIYAT, ANA_VERI, KURAL, IS_KOLU, KPI, GEREKSINIM, KARAR; durum TASLAK / ONAYLI / KALDIRILDI). Satırlar değiştirilmez ve silinmez; yeni hâl yeni sürümdür.
- `mdorm/data/maliyet_tasarim.json`: 85 satır. Altı katman (K1-K6), altı sapma türü + dönem kilidi, fiyatlama ağacı (TSF, RSF = standart maliyet + hedef marj, LSF, PRMT, YRMT, NRMT, liman/gümrük, RFOT, FİY/FOİY), sekiz maliyet ana verisi ve önerilen sahipleri (rol adıyla), R-MAL-01..12, dokuz iş kolu, sekiz KPI, MAL-01..15 ERP gereksinimi, sekiz karar bekleyen konu.
- `mdorm maliyet tohumla [--kuru]`.
- Ekran: `/anaveri/2` "Tasarım satırı" sütunu; `/maliyet-tasarim` gruplu katalog ve fiyat ağacı.
- Sınır: tutar yoktur. R-MAL kuralları katalog satırıdır, kural motorunda çalışmaz; eşikler Finans teyidi ve DMN tasarımından sonra kural motoruna gölge modda alınır. `price_node` ve `cost_snapshot` değişmedi.
