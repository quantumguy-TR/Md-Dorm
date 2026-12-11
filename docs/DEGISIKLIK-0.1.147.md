# MDORM 0.1.147.dev0 değişiklik notu

11 Aralık 2026'da DEV sunucusunda hesap açılırken bulunan iki kontrol açığı. Yeni göç 0068; göç başı `0068_hesap_denetim`.

- **Hesap açma denetim izine düşer.** Komut satırı (`ilk-yonetici`, `kullanici-ekle`), API ve ekran yollarının hepsi `login_audit` tablosuna `HESAP` satırı yazar: açan, açılan hesap (`hedef` sütunu), adres. Satır hesapla aynı işlemde yazılır.
- **`ilk-yonetici` etkin yönetici varken reddedilir.** Kimse giremiyorsa `--kurtarma` ile açılır; bu durumda açan `yerel-komut-kurtarma` olarak izlenir.

Açık kalan: W-145-1 … W-145-8 ve incelemenin sekiz küçük maddesi.
