# Ana veri kalite özeti ucu (Nexus için)

`GET /api/v1/kalite-ozeti`. Yalnız okur. Yalnız sayı döndürür; kayıt içeriği (unvan, numara, kod, IBAN) çıkmaz.

## Kimlik

Başlık `Authorization: Bearer <belirteç>`. Belirteç `MDORM_NEXUS_OKUYUCU_TOKEN_FILE` dosyasındadır (`token=<en az 16 karakter>`), varsayılan kapalıdır, yalnız DEV'te açılır. Rol `NEXUS_KALITE_OKUYUCU`: bu uç dışındaki her yol `403 YETKI` döner. Oturum açmış tüm kapsamlı ana veri birimi de okuyabilir.

| Durum | Kod | Anlam |
|---|---|---|
| 200 | | Özet |
| 401 | `OTURUM_YOK` / `OTURUM_GECERSIZ` | Belirteç yok ya da tanınmadı |
| 403 | `YETKI` | Belirteç başka yolu denedi ya da hesap yetkisiz |
| 429 | `HIZ` | Dakikalık sınır (varsayılan 12) aşıldı |

Sonuç sunucuda 60 saniye bellekte tutulur. Nexus birkaç dakikada bir sorup kendi kopyasından göstermelidir.

## Yanıt

```
{
  "surum": 1,
  "olcum_zamani": "2026-12-14T10:00:00Z",
  "mdorm_surum": "0.1.168.dev0",
  "agirliklar": {"tamlik": 25.0, "teklik": 25.0, "dogruluk": 12.5, "tutarlilik": 12.5, "guncellik": 12.5, "gecerlilik": 12.5},
  "esikler": {"yesil": 90.0, "sari": 75.0},
  "parametre_kaynagi": "D8 Veri Yönetişimi Çerçevesi bölüm 4 (tasarım paketi bölüm 4.4)",
  "genel": {"satir": 0, "temiz": 0, "sorunlu": 0, "terfi": 0, "atlandi": 0,
            "boyutlar": {"tamlik": 99.1, "teklik": 80.2, "dogruluk": null, "tutarlilik": 83.5, "guncellik": null, "gecerlilik": 97.0},
            "skor": 88.4, "bant": "SARI", "olculmeyen": ["dogruluk", "guncellik"]},
  "veri_setleri": [
    {"veri_seti": "is_ortagi", "ad": "İş ortağı", "alan": "İş ortağı",
     "satir": 0, "temiz": 0, "sorunlu": 0, "terfi": 0, "atlandi": 0,
     "boyutlar": {...}, "skor": 0.0, "bant": "SARI", "olculmeyen": [...],
     "son_yukleme": "2026-12-11T16:45:00Z",
     "sorunlar": [{"kod": "KIMLIK_COK_UNVAN", "ad": "Aynı numara farklı unvanlarla geçiyor", "boyut": "tutarlilik", "satir": 0}],
     "firmalar": [{"firma_no": "701", "satir": 0, "temiz": 0, "sorunlu": 0, "terfi": 0, "atlandi": 0, "skor": 0.0, "bant": "SARI"}]}
  ],
  "asil_kayit": [{"tablo": "party", "ad": "İş ortağı (tekil kayıt)", "sayi": 0}],
  "notlar": ["..."]
}
```

- `satir` = temiz + sorunlu + terfi (asıl kayda geçen). Atlanan satır puana katılmaz.
- Boyut değeri = o boyutta hiç sorunu olmayan satırların yüzdesi. `null` = bu veri setinde o boyutu ölçen denetim yok; sıfır değildir.
- `skor` = ölçülen boyutların D8 ağırlıklı ortalaması (ağırlık ölçülen boyutlar arasında yeniden dağılır). `bant`: `YESIL` (90 üstü), `SARI` (75-90), `KIRMIZI` (75 altı). Hiç satır yoksa `skor` ve `bant` `null`.
- Genel satırda her boyut yalnız o boyutun ölçüldüğü veri setlerinin satırlarına bölünür.
- `alan`: İş ortağı, Yönetim, Üretim, Finans; tanımsız veri seti "Diğer".
- Ölçüm yalnız Logo'dan MD-DORM'a yüklenmiş satırlar üzerindedir.

## Sorun türü ve boyut eşlemesi

`mdorm/kalite_ozeti.py` içindeki `SORUN_BOYUTU`. Yükleme modülüne yeni sorun kodu eklenirse boyutu da buraya yazılır (`tests/test_kalite_ozeti.py` bunu sınar).
