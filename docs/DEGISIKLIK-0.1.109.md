# MDORM 0.1.109.dev0 değişiklik notu

Head `0039_acl_saglik` durur. Katalog sayıları değişmedi.

- Geri alma, eski sürümü manifestteki dinleme adresi, şema, sertifika ve ağ açıklığı ile başlatır. Sağlık aynı hedefe gider.
- Sahiplik anlık görüntüsü geri yazılır. Ham ACL, yetkiyi veren ve `pg_shdepend` uzantı üyeleriyle birlikte 0 değilse başarı denmez.
- Uzantı kümesi `pg_extension` sorgusundan, imzalı anlık görüntüden kurulur. Arşiv metni okunmaz. İzin listesi dışı ad reddedilir.
- `127.0.0.2` üretimde ağ adresi değildir. Test kancası yalnız `MDORM_TEST_DINLEME=1` ve DEV veya TEST ortamında geçerlidir.
- Ağ açık `GRANT_EKSIK` yanıtını loopback, yerel bilet ve kimlikli istek `{"kod":"GRANT_EKSIK"}` olarak görür.
- `0039` aşağı `0038` ile, head aşağı `0032` temiz kurulumla aynıdır. `mdorm_rol_var` 0032'de yoktur.
- Doğrulama örneği sertifika geri çağrısını iş bitince eski haline getirir.
