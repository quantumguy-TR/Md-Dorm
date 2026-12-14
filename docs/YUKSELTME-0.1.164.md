# MDORM 0.1.164.dev0 yükseltme notu

DEV içindir. Göç yok. 0.1.163'ten gelinmiyorsa önce `YUKSELTME-0.1.163.md` (göç 0079) uygulanır.

1. Süren üretim geçişi olmadığını doğrula. Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. `alembic upgrade head` (0.1.163 birlikte kuruluyorsa 0079 uygulanır), ardından `deploy/sql/02_grant_app.sql`.
3. BP-CLM yolu: varsayılan `C:\BPCLM\bp-clm\data\bpclm.db` kullanılır; başka yerdeyse `MDORM_CLM_DB_PATH` verilir. MD-DORM süreç hesabının dosyayı okuyabildiğini doğrula. BP-CLM'ye dokunulmaz.
4. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
5. Doğrula: `/sozlesmeler` sözleşme sayısı BP-CLM ile aynı (384); BP-CLM dosyasının değişiklik zamanı MD-DORM'un açılmasıyla değişmez.

Geri dönüş: uygulamayı durdur, başlatıcıyı önceki klasöre çevir (göç yok).
