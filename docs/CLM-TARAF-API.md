# CLM taraf sözleşmesi (0.1.78)

Bu belge, BP-CLM yeni sözleşme ekranının MDORM'dan taraf seçeceği okuma sözleşmesidir. Doğrulama da MDORM üzerinden istenir. CLM Apivom'u çağırmaz. Üretim, UAT veya hukuki geçerlilik iddiası değildir. Canlı MERSİS ve MERNİS çağrısı yoktur. Sonuç resmî belge değildir.

## Kimlik

OIDC kapısı durur. `CLM_OKUYUCU` için izin listesi yalnız `/api/v1/taraf` altıdır. `/v1/parameters`, `/v1/identity/provider`, ödeme penceresi ve diğer uçlar `403` ve `YETKI` döner. Okuyucu belirteci de aynı listeye bağlıdır ve yazamaz. Doğrulayıcı belirteci yalnız doğrulama uçlarındadır. Ödeme penceresi ayrıca iş verisi okuru ister.

Boş sektör veya boş firma hiçbir kiracıyı görmez. Dolu kapsam, şirketin `scope_firma` ve `scope_sektor` kümeleriyle kesişmelidir. Kesişim yoksa şirket yok sayılır (404). Başka kiracının listesi boş döner.

DEV ortamında, varsayılan kapalı iki statik servis belirteci açılabilir. Değerler `.env` dosyasına, günlük ve URL'ye yazılmaz. Yalnız sır dosyasındadır. Linux'ta dosya grubu ve başkaları tarafından okunursa süreç açılmaz. Windows'ta karar SID iledir: sahip SID'i, SYSTEM `S-1-5-18` ve Administrators `S-1-5-32-544`. Everyone `S-1-1-0`, Users `S-1-5-32-545` ve Authenticated Users `S-1-5-11` yerelleştirilmiş adla da okuyamaz. DEV dışında bu anahtarlar reddedilir. Dosyada `firma` veya `sektor` boşsa çağrı yine reddedilir.

`CLM_OKUYUCU` dosyası `MDORM_CLM_SERVICE_TOKEN_FILE` ile açılır. Salt okur. `GET /api/v1/taraf/{party_id}/dogrulama/son` çağırabilir. `POST /api/v1/taraf/{party_id}/dogrulama` için `403` ve `YETKI` döner.

`CLM_DOGRULAYICI` ayrı dosyadır: `MDORM_CLM_DOGRULAYICI_TOKEN_FILE`. Yalnız `POST /api/v1/taraf/{party_id}/dogrulama` ve `GET .../dogrulama/son` kullanır. Başka taraf yazması ve şirket listesi `403` döner. Belirteç başına dakikalık hız sınırı ve günlük çağrı tavanı vardır. Aşım `429` ile `HIZ` veya `KOTA` döner. Her `POST` denetiminde `rol` alanı `CLM_DOGRULAYICI` yazar. Belirteç denetim satırında yoktur.

Belirteçsiz veya geçersiz çağrılar `/api/v1/taraf` üzerinde denetlenir. Denetim satırında belirteç yoktur. Aynı kaynaktan gelen anonim denetim dakikada sınırlıdır; sınırdan sonrası yine `401` döner ama yeni satır yazılmaz.

```
token=<en az 16 karakter>
firma=702
sektor=04
```

Her çağrı denetlenir. Dakikada sınırlı sayıda okuma kabul edilir. Sınır aşımı `429` ve `HIZ` döner.

## Uçlar

`CLM_OKUYUCU` için yazma yoktur. Şirket listesine `POST` `405` döner. Doğrulama yazısı yalnız `CLM_DOGRULAYICI` rolündedir.

### `POST /api/v1/taraf/{party_id}/dogrulama`

Rol: `CLM_DOGRULAYICI`. Okuyucu `403`.

```json
{"kart": "SirketKarti01", "gerekce": "ONBOARDING", "force": false, "force_neden": ""}
```

`kart` `SirketKarti01`, `SirketKarti02`, `SirketKarti03`, `SirketKarti04` veya `SubeKarti01` olur. `gerekce` `ONBOARDING`, `IMZA_ONCESI`, `YENILEME` veya `RISK` olur. Kanonik gerekçe alanı `force_neden` dir. BP-CLM'nin gönderdiği `force_gerekce` aynı değerin takma adıdır. İkisi birden ve farklı metinle gelirse `422` ve `CELISKI` döner. Aynı metin kabul edilir. Başka bir fazla alan `422` ve `BICIM` ile reddedilir. `force` doğruysa gerekçe boş olamaz (`422`, `BICIM`). Denetim satırı gerekçeyi `force_neden` adıyla yazar. Taze sorgu günlük bütçeye yazılır. `force` yanlışsa önbellek ücretsiz kalabilir.

Yanıt şeması `docs/clm-dogrulama-sozlesmesi.json` (JSON Schema draft 2020-12). `dogrulama` `DOGRULANDI`, `INCELEME`, `BULUNAMADI`, `KAPSAM_DISI`, `SAGLAYICI_KAPALI` veya `HATA` olur. `resmi_belge` her zaman yanlıştır. `kaynak` `APIVOM_ATLAS/MERSIS` dir. Ham sicil, ortak ve temsilci kişi verisi yanıtta yoktur. Sağlayıcı kapalıysa HTTP `200` ve `SAGLAYICI_KAPALI` döner, dış çağrı yapılmaz. Kanıt satırı yazılamazsa yanıt yine HTTP `200` ve `HATA` olur; `kanit_id` boştur, `inceleme_nedenleri` `KANIT_YAZILAMADI` içerir. Ücret bütçede kalır. Bu çağrı için kanıt satırı yoktur.

### `GET /api/v1/taraf/{party_id}/dogrulama/son`

Rol: `CLM_OKUYUCU` veya `CLM_DOGRULAYICI`. Son kayıtlı sözleşme gövdesini döner. Kayıt yoksa `404` ve `YOK`. Kanıtı yazılamayan `HATA` çağrısı satır bırakmaz; bu uç o çağrı için `404` döner. Yaşlanmış veya hiç yazılmamış önbellek burada görünmez.

### `GET /api/v1/taraf/sirketler`

Sorgu: `q`, `vkn`, `mersis`, `sayfa` (varsayılan 1), `boyut` (varsayılan 20, en çok 50).

```json
{
  "kayitlar": [
    {
      "mdorm_id": "sirket-702",
      "unvan": "Sentetik Alici",
      "vkn": "1234567890",
      "mersis_no": "1234567890123456",
      "mersis": {"durum": "NOT_CONFIGURED", "checked_at": null},
      "kiraci": {"firma": ["702"], "sektor": ["04"]}
    }
  ],
  "sayfa": 1,
  "boyut": 20,
  "toplam": 1
}
```

`mersis.durum` yalnız `NOT_CONFIGURED`, `MATCH`, `MISMATCH` veya `PENDING` olur. Kayıt yoksa `NOT_CONFIGURED` ve `checked_at` boştur. `MATCH` resmi kanıt değildir ve temsil yetkisi doğurmaz.

### `GET /api/v1/taraf/kisiler`

Gerçek kişi araması. `party_type = GERCEK`. Tüzel kayıt dönmez. Sorgu: `q`, `tckn`, `sayfa`, `boyut`. `tckn` depodaki değerle aranır; yanıtta her zaman maskelenir. Ham TCKN gövdeye yazılmaz.

```json
{
  "mdorm_id": "kisi-yetkili",
  "unvan": "Sentetik Imza",
  "tckn": "10*******46",
  "mernis": {"durum": "MATCH", "checked_at": null},
  "kimlik_eslesmesi_yetki_degildir": true,
  "kiraci": {"firma": ["702"], "sektor": ["04"]}
}
```

`mernis.durum` şirket MERSİS alanı ile aynı dört değerdir. `MATCH` kimlik kanıtı ve temsil yetkisi değildir.

### `GET /api/v1/taraf/sirketler/{mdorm_id}/yetkililer`

Kişi, ancak bir `representation_authority` kaydına üye ise döner. MERNİS `MATCH` olup temsil kaydı olmayan kişi listelenmez.

```json
{
  "mdorm_id": "kisi-yetkili",
  "unvan": "Sentetik Imza",
  "tckn": "10*******46",
  "yetki": {
    "id": "yetki-1",
    "imza_turu": "TEK",
    "kapsam_notu": "imza limiti",
    "tutar_limiti": "1000",
    "limitsiz": false,
    "para_birimi": "TRY",
    "sozlesme_turu": "CT-01",
    "gecerlilik_baslangic": "2026-01-01T00:00:00+00:00",
    "gecerlilik_bitis": null,
    "iptal": false,
    "gecerli": true,
    "gecersizlik_nedeni": null,
    "kiraci": {"firma": ["702"], "sektor": ["04"]}
  },
  "mernis": {"durum": "NOT_CONFIGURED", "checked_at": null},
  "kimlik_eslesmesi_yetki_degildir": true
}
```

`tckn` her rolde maskelidir. Ham TCKN yanıtta ve denetim ayrıntısında yoktur. `kimlik_eslesmesi_yetki_degildir` her kayıtta doğrudur. `imza_turu` `TEK` veya `MUSTEREK` olur. `iptal` temsil kaydının iptal satırı varsa doğrudur. `limitsiz` doğrudur ise tutar tavanı yoktur ve `tutar_limiti` boştur. `limitsiz` yanlış ve `tutar_limiti` boşsa tavan bilinmiyordur; tutarlı bir sözleşmede yetki kullanılmaz. `gecerli` sunucu saatine göredir. `gecersizlik_nedeni` `IPTAL`, `SURESI_DOLDU`, `HENUZ_BASLAMADI`, `SOZLESME_TURU`, `PARA_BIRIMI`, `LIMIT_BILINMIYOR` veya `LIMIT_ASILDI` olur; kayıt yürürlükteyse boştur. İptal, süre ve başlangıçtan önce gelir. Bu alan hukuki imza görüşü değildir.

İsteğe bağlı sorgu `tutar`, `para_birimi` ve `sozlesme_turu` uygunluğu sunucuda hesaplar. Tutar verilmezse limit nedenleri üretilmez. `sozlesme_turu` istendiyse ve temsil kaydının `contract_type` satırı boşsa sonuç `SOZLESME_TURU` ile kapanır.

### `GET /api/v1/taraf/sablonlar`

Şablon listesi. Şablon tablosunda kiracı sütunu yoktur; liste, dolu kapsamlı her okuyucuya açıktır. Boş kapsam `403` ve `KAPSAM` döner. Dakikalık okuma sınırı şirket listesiyle aynıdır. Aşım `429` ve `HIZ` döner.

### `GET /api/v1/taraf/sozlesmeler/{contract_id}/yukumlulukler`

### `GET /api/v1/taraf/sozlesmeler/{contract_id}/kritik-tarihler`

Sözleşmenin taraflarından biri çağıranın `scope_firma` ve `scope_sektor` kümeleriyle kesişmelidir. Kesişim yoksa veya sözleşme yoksa `404` ve `YOK` döner. Başka kiracının satırı listelenmez. Dakikalık okuma sınırı şirket listesiyle aynıdır. Aşım `429` ve `HIZ` döner.

### `GET /api/v1/taraf/taksonomi`

Sözleşme türleri, maddeler ve tür-madde matrisi. `catalog_version` ve `source_sha256` katalog kaynağının özetidir. Kiracıya bölünmez; boş kapsam yine reddedilir.

### `GET /api/v1/taraf/malzeme`

Sorgu: `q`, `sayfa`, `boyut`. Mal ve hizmet kodları kiracı kapsamıyla süzülür.

```json
{
  "kayitlar": [
    {"mdorm_id": "mal-1", "kod": "HIZ-01", "tur": "HIZMET", "kaynak": "SENTETIK", "kiraci": "702", "aktif": true}
  ],
  "sayfa": 1,
  "boyut": 20,
  "toplam": 1
}
```

## Hata

| Kod | HTTP | Anlam |
| --- | --- | --- |
| `OTURUM_YOK` / `OTURUM_GECERSIZ` | 401 | Belirteç yok veya OIDC doğrulanamadı |
| `YETKI` | 403 | Rol bu uç için uygun değil. Okuyucu doğrulama yazamaz. Doğrulayıcı başka taraf verisi yazamaz |
| `KAPSAM` | 403 | Kapsam boş |
| `YOK` | 404 | Şirket, sözleşme veya doğrulama kaydı bu kapsamda yok |
| `SAYFA` | 422 | Sayfa veya boyut aralığı dışında |
| `BICIM` | 422 | Kart, gerekçe veya `force` gerekçesi eksik. Bilinmeyen alan da bu kodla reddedilir |
| `CELISKI` | 422 | `force_neden` ve `force_gerekce` birlikte ve farklı |
| `HIZ` | 429 | Belirteç başına dakikalık sınır |
| `KOTA` | 429 | Doğrulayıcı günlük çağrı tavanı |
| `BUTCE` | 429 | `force` günlük bütçeyi aşar |

CLM sağlayıcısı bu sözleşmeyi uygular. MDORM'dan CLM'ye veya Logo'ya yazma bu uçlarla yapılmaz.
