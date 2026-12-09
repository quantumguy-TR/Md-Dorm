# MDORM 0.1.38.dev0 değişiklik notu

0.1.37 paketinin (`c8a65078ebf68131a364f3b0c8f57c34c058769147db7363480d442a4bb266d8`) üzerine küçük bir düzeltmedir. DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir.

## Temsil tavanı

`amount_limit` boşluğu artık “limitsiz” değildir. Yeni göç `0011_limitsiz`, `representation_authority` tablosuna `unlimited boolean NOT NULL DEFAULT false` ekler. `unlimited` doğru ise `amount_limit` boş olmak zorundadır. Boş tavan ve `unlimited` yanlış ise tavan bilinmiyordur: tutar taşıyan sözleşmede yetki kapalıdır. `02_grant_app.sql` sütunu yeniden verir.

`GET /api/v1/taraf/sirketler/{id}/yetkililer` alanı `limitsiz` döner. İsteğe bağlı `tutar`, `para_birimi` ve `sozlesme_turu` uygunluğu sunucuda hesaplar. Nedenler: `LIMIT_BILINMIYOR`, `LIMIT_ASILDI`, `PARA_BIRIMI`, `SOZLESME_TURU`. Tarih ve iptal nedenleri durur.

`GET /api/v1/taraf/taksonomi` tür, madde, matris, `catalog_version` ve `source_sha256` döner. Yalnız `CLM_OKUYUCU`. Boş kapsam reddedilir.

Sözleşme `docs/CLM-TARAF-API.md` içindedir.

Windows ACL kararı SID iledir: sahip, `S-1-5-18`, `S-1-5-32-544`. `S-1-1-0`, `S-1-5-32-545` ve `S-1-5-11` yerelleştirilmiş adla da reddedilir. Erken `403`, `401` ve `429` yanıtları normal yanıtın güvenlik başlıklarını taşır. OpenAPI `gecerli`, `gecersizlik_nedeni`, `limitsiz` ve `/api/v1/taraf/taksonomi` şemasını içerir.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 179 geçti, 0 kaldı, 4 atlandı. Toplam 183.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: laboratuvar sır dosyası bu koşuda yok.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok.
