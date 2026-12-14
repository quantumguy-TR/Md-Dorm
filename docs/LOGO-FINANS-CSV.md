# Logo finans ana verisi: dışa aktarım dosya biçimi (0.1.166)

Logo'dan yalnız SELECT ile çıkarılır; Logo'ya yazılmaz. Firma başına ve veri seti başına bir dosya:
`<veri_seti>_<firma>.csv`, UTF-8, ayraç `;`, ilk satır başlık. Tarihler `YYYY-AA-GG`. Aktif `1` = kullanımda
(Logo ACTIVE 0 = kullanımda; çıkarım sırasında çevrilir). Yükleme:
`mdorm aktarim yukle-finans --veri-seti <set> --dosya <yol> --kaynak logo --firma <firma>`.
Yükleme sırası: banka, banka_hesabi, kasa, cek_senet, teminat (banka bağı denetimi banka listesine bakar).

| Veri seti | Kaynak (Logo) | Başlıklar |
|---|---|---|
| banka | LG_<f>_BNCARD | firma_no; kod; ad; sube; aktif |
| banka_hesabi | LG_<f>_BANKACC | firma_no; kod; ad; banka_kodu; iban; doviz; kategori (HESAP, POS, KREDI); ticari (1/0); aktif; son_hareket |
| kasa | LG_<f>_KSCARD | firma_no; kod; ad; doviz; aktif; son_hareket |
| cek_senet | LG_<f>_01_CSCARD | firma_no; portfoy_no; kategori (CEK, SENET); yon (ALINAN, VERILEN); durum (PORTFOY, TAHSILDE, CIRO, KAPALI, IADE, KARSILIKSIZ, DIGER); vade; tutar; doviz; banka_adi; cari_kodu; son_hareket |
| teminat | LG_<f>_01_COLLATRLCARD | firma_no; kod; ad; kategori (MEKTUP, IPOTEK, DIGER); yon; banka_kodu; baslangic; bitis; tutar; doviz; acik (1/0) |

Kişisel veri: çek/senette cari vergi ya da kimlik numarası, keşide eden adı, çek seri numarası alınmaz; yalnız Logo
cari kodu. Doviz ISO kodu (TRY, USD, EUR); Logo döviz türü numarası çıkarımda çevrilir.

Çek/senet kapsamı kullanıcı kararına göre süzülür (açık olanlar ve son 24 ayda hareketli olanlar önerildi).

İşaretlenen sorunlar: `mdorm/aktarim_finans.py` FINANS_SORUNLARI.
