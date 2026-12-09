# MDORM 0.1.92.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.91 durur. Yeni göç dosyası yoktur. Head `0026_butce_satir` durur.

- `POST /api/v1/taraf/{party_id}/dogrulama` kanonik gerekçe alanı `force_neden` kalır. `force_gerekce` aynı değerin takma adıdır. İkisi farklıysa `422` ve `CELISKI`. Bilinmeyen alan `422` ve `BICIM`. `force` açık ve gerekçe boşsa `BICIM` durur. Denetim satırı `force_neden` yazar.
- `GET /api/v1/taraf/sablonlar`, `/sozlesmeler/{id}/yukumlulukler` ve `/kritik-tarihler` diğer CLM okumalarıyla aynı dakikalık hız sınırını kullanır. Yükümlülük ve kritik tarih, sözleşme tarafları kiracı kapsamıyla kesişmezse `404` ve `YOK` döner. Şablon tablosunda kiracı sütunu yoktur; boş kapsam yine `403` ve `KAPSAM` döner.
