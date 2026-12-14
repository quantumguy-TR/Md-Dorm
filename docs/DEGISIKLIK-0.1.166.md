# MDORM 0.1.166.dev0 değişiklikleri

Göç `0080_finans_aktarim` (aktarim_parti / aktarim_kod veri seti listesine banka, banka_hesabi, kasa, cek_senet, teminat eklenir; var olan veri değişmez).

- Finans ana verisi toplu aktarımı (`mdorm/aktarim_finans.py`, komut `aktarim yukle-finans`): Logo'dan yalnız okunarak çıkarılan banka, banka hesabı (POS dahil), kasa, çek/senet ve teminat listeleri ara tabloya yazılır. Dosya biçimi `docs/LOGO-FINANS-CSV.md`.
- Sorunlar: IBAN boş/geçersiz/tekrar, banka kartı yok, 24 ay hareketsiz, döviz geçersiz, vadesi geçmiş portföy, müşteri çekinde banka adı boş, tutar geçersiz, teminat bitişi boş ya da süresi geçmiş açık, kategori geçersiz, tarih okunamadı.
- Ana veri > Finans ekranında "Kaynaktan aktarılan / Temiz" sütunları; düzeltme Aktarım ekranından. Asıl tablolara geçiş bu sürümde yoktur.
