# MDORM 0.1.125.dev0 değişiklik notu

DEV içindir. 0001–0050 göç baytları değişmedi. Yeni göç `0051_aday_ad`.

- Kart, CLM adayını `aktivasyon_aday_id` ile adlandırır. `YENI` onayı tarafı açıp kartı aynı işlemde bağlar.
- Grup içi şirket listesi dört gözle, VKN özeti üzerinden yürür. `grup_ici` bu listeden türetilir.
- `mdorm_app` `party.grup_ici` sütununu doğrudan değiştiremez.
- `PUBLIC` icra, public şemada uzantı üyesi olmayan işlevlerden kapatılır.
- Olay teslim hatası üstel geri çekilir. Beşinci denemede `aktiflesti` de `OLU` olur.
- Aynı taraf ve kart için sözleşme bağı bir satırdır. Olmayan `party_id` olay gövdesi reddedilir.
