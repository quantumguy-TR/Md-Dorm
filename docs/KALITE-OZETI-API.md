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

## KYB özeti (0.1.182): `GET /api/v1/kyb-ozeti`

Aynı Nexus okuyucu belirteci ve hız sınırıyla okunur. Kalite özetinden farklı olarak **firma adı ve Logo kart kodu içerir**; Nexus ekranında kimin göreceği Nexus izniyle belirlenir.

```json
{
  "surum": 1, "olcum_zamani": "...Z", "mdorm_surum": "0.1.182.dev0", "son_kyb_sorgusu": "...Z",
  "tanimlar": {"musteri_onek": ["120"], "calisan_onek": ["195", "196", "335"], "riskli_bant": ["kritik", "yuksek"], "riskli": "..."},
  "huni": {"is_ortagi": 0, "gercek": 0, "tuzel": 0, "calisan": 0, "calisan_musteri": 0, "gercek_musteri": 0, "gercek_diger": 0,
           "logo_bagli": 0, "musteri": 0, "tuzel_musteri": 0, "tuzel_vkn": 0, "tuzel_vkn_yok": 0, "taranan": 0, "taranan_musteri": 0,
           "bulunan": 0, "bulunamadi": 0, "tuzel_taranmadi": 0, "riskli": 0, "riskli_musteri": 0, "riskli_agir_bayrak": 0},
  "kart": {"toplam": 0, "gercek": 0, "tuzel": 0, "tur_bilinmiyor": 0, "bagli": 0, "musteri": 0, "musteri_bagli": 0, "calisan": 0, "riskli": 0},
  "venn": {"kumeler": {"A": "Müşteri", "B": "Tüzel kişi", "C": "fraud.com'da taranan", "D": "Riskli"},
           "bolgeler": {"A_B_C": 0, "A_B": 0, "A": 0, "B_C": 0, "B": 0, "A_C": 0, "C": 0, "hicbiri": 0},
           "riskli_musteri": 0, "riskli_musteri_degil": 0},
  "bant": {"kritik": 0, "yuksek": 0, "orta": 0, "dusuk": 0, "gostergesiz": 0, "yok": 0},
  "bayrak": {"konkordato": 0, "iflas": 0, "kayyim": 0, "haciz": 0, "tasfiye": 0, "terkin": 0, "mahkeme": 0},
  "riskli_bant": {}, "riskli_oneri": {}, "riskli_firma_kumesi": {"701+707": 0},
  "riskli_liste": [{"party_id": "...", "kod": "...", "unvan": "...", "grup_ici": false, "musteri": true, "bant": "yuksek",
                    "skor": "40", "bayraklar": ["iflas"], "kyb_durum": "AKTIF", "oneri": "YUKSEK",
                    "kartlar": [{"firma_no": "702", "kart_kodu": "120.16.03"}]}],
  "notlar": ["..."]
}
```

- Bölge adları: `A_B_C` = müşteri ∩ tüzel ∩ taranan; `A_B` = müşteri ∩ tüzel, taranmamış; `A` = yalnız müşteri (gerçek kişi müşteri); `hicbiri` = müşteri olmayan, taranmamış gerçek kişi. Bölgelerin toplamı `huni.is_ortagi`.
- Kart sayıları (firma + kart kodu) tekildir; `bagli` = asıl kayda geçmiş iş ortağına bağlı kart.
- Bakiye bu uçta yoktur; Nexus Logo'dan okur.
