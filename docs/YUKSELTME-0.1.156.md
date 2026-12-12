# MDORM 0.1.156.dev0 yükseltme notu

DEV içindir. 0.1.155'ten bir göç vardır: 0075 (`party_risk` tablosu; hesap açma ve rol verme işlevlerinde rol listesi genişler; var olan veri değişmez).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat; sağlık `hazir`; `audit verify`.
4. Kural katmanını dilimlerle çalıştır: `risk hesapla --azami 5000` (tekrarlanabilir; değişmeyen sonuç yeniden yazılmaz), `risk ozet`.
5. Karar verecek kişilere "Rol ver" ile risk_satinalma, risk_finans ya da hukuk rolü ve kapsam verilir.

Geri dönüş: başlatıcıyı önceki klasöre çevir; bu rollere sahip hesap varsa önce rolünü değiştir; `alembic downgrade 0074_aktarim_uretim` (risk satırları silinir).
