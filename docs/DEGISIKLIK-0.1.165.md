# MDORM 0.1.165.dev0 değişiklikleri

- Kod çakışması karar ekranı (`/aktarim/uretim/karar`, kullanıcı isteği 14.12.2026). Firmadaki Logo kartının kodu grup kaydında başka adla varsa satır karar bekler; ekran firmadaki adı ve grup kaydındaki adı yan yana, ad benzerliği (pg_trgm) yüksek olan önce gösterir. Karar: "Aynı malzeme" (kart var olan grup kaydına bağlanır, grup kaydının adı değişmez, kapsam genişler) ya da "Farklı malzeme" (`<firma>-<kod>` koduyla ayrı kayıt açılır). Benzerliği verilen eşiğin üstündeki satırlar toplu işaretlenebilir (varsayılan 0,80; karar yine insanındır). Karar geri alınmaz, yükleyen karar veremez (DORT_GOZ). Denetim: `AKTARIM_TERFI`, `uretim-karar:<firma>`.
- Geçiş ekranında firma satırında "N kod çakışmasına karar ver" bağlantısı.
- Düzeltme: "Son basış" saati artık İstanbul saatiyle gösterilir (önce veritabanı oturum saatini "UTC" diye basıyordu).
- Göç yok (baş `0079_sicil_kart`).
