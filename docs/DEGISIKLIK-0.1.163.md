# MDORM 0.1.163.dev0 değişiklikleri

Göç `0079_sicil_kart`. Kullanıcı isteği 14.12.2026 (KTO/TOBB Şirket Kartı alanları ve gerçek kişi hazırlığı).

- Şirket Kartı 02: UAVT adres kodu, mahalle, posta kodu, sermaye tutarı ve para birimi, bütün NACE kodları.
- Şirket Kartı 03: yetki bitişi, yetki kapsamı, kişi türü (gerçek/tüzel), pay tutarı ve yüzdesi. Temsil şekli boş ya da "tanımsız" gelen yetkiliye "imza sirküleri / TTSG ilanıyla teyit gerekir" işareti. Anonim şirkette ortaklığın yalnız tescilli yapı olduğu notu.
- Şirket Kartı 04: `party_sicil_serh` (iflas, konkordato, tasfiye, kayyım, tedbir, rehin, haciz; karar tarihi, mühlet bitişi, mahkeme) ve `party_sicil_sube`. Satırlar değiştirilemez.
- Gerçek kişi: şahıs işletmesi (tacir) aynı sicil tablolarında `kayit_turu = SAHIS_ISLETMESI`; ticari mümessil/vekil (MUMESSIL) ve velayet, vesayet, yasal danışmanlık şerhleri. VKN'si olan gerçek kişiler sicil sorgu adaylarına girer (tüzel kişilerden sonra).
- Bireysel kişi: `party_kimlik_dogrulama` (KPS, e-Devlet onaylı paylaşım, KYC sağlayıcısı ya da belge). Yalnız sonuç ve eşleşme işaretleri, vefat, UAVT ve hukuki dayanak tutulur; anne/baba adı, doğum yeri, medeni hal ve kimlik kartı seri numarası saklanmaz (gönderilirse 422 KVKK). `GET /v1/parties/{id}/dogrulama-akisi`, `POST /v1/parties/{id}/kimlik-dogrulama` (KVKK sorumlusu, ana veri birimi ya da servis hesabı).
- Risk kuralları RISK-KURAL-2: tasfiye/kayyım/tedbir (kritik), rehin/haciz (uyarı), ehliyet kısıtı (kritik, Hukuk'a), vefat (kritik), kimlik eşleşmedi (uyarı), doğrulama yapılmadı (bilgi eksik).
- İş ortağı sayfası yeni alanları, şerhleri, şubeleri, mümessilleri ve gerçek kişinin doğrulama yolunu gösterir; şahıs işletmesi sicili yalnız maskesiz görme yetkisinde.
- Bilinen sınır: TOBB yanıtının gerçek alan adları görülmedi; ayıklama aday adlarla yapılır, ilk gerçek sorgudan sonra daraltılır. ESBİS (esnaf) ve KPS bağlantısı yok.
