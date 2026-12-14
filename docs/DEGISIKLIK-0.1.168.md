# MDORM 0.1.168.dev0 değişiklikleri

- Ana veri kalite özeti ucu: `GET /api/v1/kalite-ozeti` (kullanıcı isteği 14.12.2026: Nexus'ta bir ekranda ana veri kalitesi özetlensin). Yalnız okur, yalnız sayı döndürür; unvan, numara, kod gibi kayıt içeriği çıkmaz. İçerik: veri seti ve firma başına satır, temiz, sorunlu, asıl kayda geçen, atlanan sayıları; sorun türü sayıları; altı kalite boyutu ve D8 ağırlıklı puan; asıl tablolardaki kayıt sayıları. Sözleşme: `docs/KALITE-OZETI-API.md`.
- Puan: her sorun türü bir kalite boyutuna bağlıdır (`mdorm/kalite_ozeti.py`, `SORUN_BOYUTU`). Bir veri setinde bir boyutu ölçen denetim yoksa o boyut `null` (ölçülmedi) döner ve puana katılmaz. Doğruluk hiçbir veri setinde ölçülmüyor; güncellik yalnız finans verisinde. Ağırlık ve eşikler D8 bölüm 4 (tasarım paketi bölüm 4.4): tamlık 25, teklik 25, diğer dört boyut 12,5; 90 üstü yeşil, 75-90 sarı, altı kırmızı.
- Nexus okuyucu belirteci: ayrı sır dosyası, varsayılan kapalı (`MDORM_NEXUS_OKUYUCU_TOKEN_ENABLED`, `MDORM_NEXUS_OKUYUCU_TOKEN_FILE`, `MDORM_NEXUS_OKUYUCU_RATE_PER_MINUTE`, varsayılan 12). Rolü `NEXUS_KALITE_OKUYUCU`; bu uç dışındaki her yol ve her yazma 403 döner. CLM belirteçleriyle aynı değer olamaz. Belirteç günlüğe ve denetime yazılmaz.
- Ucu oturum açmış tüm kapsamlı ana veri birimi de okuyabilir (tarayıcıdan denetim için).
- Sonuç bir dakika bellekte tutulur. Başarılı okuma denetim zincirine satır yazmaz (içerik yalnız toplam sayıdır).
- Göç yok (baş `0080_finans_aktarim`).
