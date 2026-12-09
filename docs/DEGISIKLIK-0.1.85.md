# MDORM 0.1.85.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.84 durur.

- Yerinde geri yükleme `pg_restore` ardından resmi `02_grant_app.sql` dosyasını uygular ve uygulama rolünü okumadan eşit demez.
- Eski sürüm ayağa kalkıp sağlık 200 ve beklenen sürümü döndürmeden son satır `Geri alma ESIT` olmaz. Aksi `KALDI` ve çıkış 1'dir.
- Geri başlatma `MDORM_PROVA_*` ortamını sürece taşımaz.
- Kaplama prova kırığı `Prova kaplama kirildi` cümlesini yazar.
