# MDORM 0.1.84.dev0 değişiklik notu

DEV dilimidir. Canlı Apivom, Nexus, CLM veya kamu çağrısı yoktur. 0.1.83 durur.

- Maske yol bazındadır. İzinli olmayan her dizgi ve dizgi listesi, derinliği ne olursa olsun, kapanır. Şube, sermaye, kök yetkili ve kurul listesi dahildir.
- Kanıt yazılamazsa ücretli çağrı iade edilmez. Harcama günlük bütçede kalır, yanıt `HATA` olur ve denetime düşer. Bütçe 0,80 iken kanıt hep bozulsa da en çok iki ücretli çağrı yapılır.
- Her ayırmanın kendi satırı ve zamanı vardır. Temizlik yalnız on dakikadan eski satırı düşürür.
- Üretilen OpenAPI istek ve yanıtında kart, gerekçe, doğrulama, kaynak ve resmi belge kısıtları vardır.
- `ui/belge_routes.yukle` düz işlevdir.
- Bütçe doluyken daha önce ücretsiz önbelleğe yazılmış doğrulama, ayırma ve sağlayıcı çağrısı olmadan 200 döner.
