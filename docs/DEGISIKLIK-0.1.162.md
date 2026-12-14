# MDORM 0.1.162.dev0 değişiklikleri

- Ürün ağacı satır türü kuralı (üretim cevabı 14.12.2026, canlı veriyle sınandı): Logo satır türü 0 ve 1 bileşendir (tür 1 önceki aşamanın yarı mamul girdisi); tür 3 yan ürün, tür 4 çıktıdır ve bileşen sayılmaz. Başka bir tür görülürse reçete geçer ama "eksik satırla geçti" diye işaretlenir.
- Eksik geçmiş reçetelerin tamamlanması (kullanıcı kararı 14.12.2026): `/aktarim/uretim` ekranında "Önce say" ve "Yeni sürümle tamamla". Her reçete için tüm bileşenleriyle yeni `bom_header` sürümü açılır, firma bağı yeni sürümü gösterir, `teyit_bekleyen_satir` sıfırlanır. Eski sürüm silinmez ve değiştirilmez. Bir bileşeni çözülemeyen reçete olduğu gibi kalır. Yükleyen tamamlayamaz (DORT_GOZ). Denetim: `AKTARIM_TERFI`, `recete-tamamla:<firma>`.
- "Ürün ağaçlarını da geçir" kutusu yeniden açık (`RECETE_TEYITLI = True`); bekleyen ürün ağacı olan firmada düğme görünür.
- Göç yok (baş `0078_recete_teyit`). Rota süresi asıl kayıtta tutulmuyor; üretimin "dakika" cevabı bu sürümde bir şeyi değiştirmez.
