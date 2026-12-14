# MDORM 0.1.169.dev0 değişiklikleri

Göç `0081_kisi_kurum_bag`: `kisi_kurum_bag` ve `kisi_kurum_bag_olay` (yalnız eklenir), `party_role` rolüne `BIREYSEL_MUSTERI`, kimlik doğrulama yöntemine `SICIL_CAPRAZ`.

- Tekil kişi kartı (golden record): bir gerçek kişi tek party kaydıdır; şirketlerdeki imza yetkilisi, ortak, ticari mümessil ve denetçi rolleri bağ satırıyla, bireysel müşteri rolü party_role ile tutulur (`mdorm/kisi_kurum.py`).
- Öneri: şirketin güncel sicilindeki gerçek kişi satırı, adı ve maskeli TCKN deseni (ör. 123*****890) tek kişi kartıyla uyuşursa ONERI. Maskesiz satır ve birden çok aday öneri üretmez; kişi kartı yoksa kart açılmaz, sayılır. Onay `/kisi-bag` ekranında; öneriyi üreten onaylayamaz (DORT_GOZ).
- Çapraz doğrulama: `POST /v1/kisi-bag/capraz-dogrula` ibraz edilen TCKN ve ad-soyadı sicil deseniyle karşılaştırır; sonuç `party_kimlik_dogrulama`'ya SICIL_CAPRAZ olarak yazılır, uyuşursa bağ AKTIF olur. TCKN saklanmaz, denetim izine yazılmaz.
- Süre takibi: yetki bitişi geçen ya da güncel sicilde artık görünmeyen AKTIF bağ `mdorm kisi yetki-denetle` (günlük görev) ile PASIF olur; ekranda okuma anında da pasif görünür. Bireysel müşteri rolü ve öteki bağlar etkilenmez.
- Uçlar: `GET /v1/parties/{id}/kurum-baglari`, `POST /v1/kisi-bag/oner`, `POST /v1/kisi-bag/{id}/karar`, `POST /v1/kisi-bag/yetki-denetle`, `POST /v1/parties/{id}/bireysel-musteri`. İş ortağı sayfasında "Kurumlardaki rolleri" / "Bağlı kişiler".
