# MDORM 0.1.181.dev0 değişiklikleri (30.12.2026)

Kullanıcı isteği: "Unvanı farklı yazılmış 1.487 kart için isimlerin benzerlik yüzdesini ekleyebilir misin?"

- /altin-isaret ekranına **Benzerlik** sütunu eklendi. Sütun, MD-DORM unvanı ile fraud.com unvanının benzerlik yüzdesini gösterir.
- **Ölçme yöntemi:** İki unvan önce `normalize_title` ile sadeleştirilir. Sonra PostgreSQL pg_trgm `similarity()` fonksiyonu ile harf üçlülerine göre karşılaştırılır. MD-DORM'un mükerrer eşleme eşikleri de aynı ölçüyü kullanır.
- **Dağılım:** Unvanı farklı adaylar dört aralığa ayrılır: %90 ve üstü, %70–89, %50–69, %50'nin altı. Ekranda her aralığın kart sayısı görünür.
- **Süzgeç ve sıralama:** Liste benzerlik aralığına göre süzülebilir. Unvanı farklı kartlar benzerliği yüksekten düşüğe sıralanır.
- **Toplu onay:** Toplu onay ve ret, seçilen benzerlik aralığıyla sınırlanabilir.
- Göç yok.
