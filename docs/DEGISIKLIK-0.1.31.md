# MDORM 0.1.31.dev0 değişiklik notu

0.1.30.dev0 üzerine çevrimdışı sözleşme belgesi dilimi eklendi. 0001–0009 göçleri, `tool_pin`, `app.launch` ve `mdorm_guard` aynıdır. Üretim, UAT ve 86 madde kabulü değildir. Gerçek MERSİS, MERNİS, Nexus yazımı ve CLM yazımı yoktur.

## Mimari

PDF, SHA-256 ile içerik adresli dosya deposuna yazılır (`var/belge` veya `MDORM_BLOB_ROOT`). Aynı özet tekrar yazılmaz; üzerine yazma yoktur. Kayıt `contract_document` ile sözleşme kartına ve kart sürümüne bağlanır. Sihirli bayt `%PDF-` ve 8 MiB sınırı vardır.

Metin katmanı `pypdf` ile sayfa sayfa okunur. Madde başlıkları `Madde 1`, `1.`, `MADDE 1 -`, `Article` ve `Clause` kalıplarıyla bölünür. Her bölüt 67 maddelik kütüphaneyle kural ve anahtar kelime skoru alır; sayfa ve madde kodu saklanır. Tür önerisi ve 786 matrise göre eksik maddeler `REVIEW` döner. `karar` her zaman yanlıştır.

Alan önerileri durum `ONERI` ile gelir. Kullanıcı kabul, düzeltme veya ret eder. Karar ayrı ekleme kaydıdır; öneri satırı değişmez. Kim ve zaman denetim izine yazılır. Güven 0,60 altı hukuk kuyruğuna düşer. TCKN yanıtta ve izde maskelidir. VKN ve MERSİS biçimi `REVIEW`dir; resmi eşleşme değildir.

Portal kartı tarayıcının yerleşik görüntüleyicisini aynı kökten açar. CDN ve PDF.js paketi yoktur. Madde düğmesi ilgili sayfaya gider. PDF ucu `inline` ve `Range` destekler. Her okuma denetlenir. Depodaki bayt kayıtlı özete uymazsa 409 döner. `KISISEL` sınıfını hassas rol veya hukuk görür.

Taranmış PDF için `mdorm.ocr_port.read_scan` `NOT_CONFIGURED` döner. Ağ çağrısı yoktur.

Yeni göç `0010_sozlesme_belge`, `0009_sozlesme_taslak` sonrasındadır. Geri alma yeni tabloları kaldırır. `contract_card` satırı durur.

## Bağımlılık

`pypdf==6.1.1`, lisans BSD-3-Clause. Tekerlek `pypdf-6.1.1-py3-none-any.whl`, SHA-256 `7781f99493208a37a7d4275601d883e19af24e62a525c25844d22157c2e4cde7`. Saf Python tekerlektir; çevrimdışı `pip download` ile paketlenir. Uygulama kilidine eklendi.

## Alan eşleme

Katalog sürümü `2026-11-12`. CLM ürünü `SECILMEDI`. Ekran adları yapılandırmadır, hukuki görüş değildir.

| Kod | Ekran | Hedef notu | Sınıf |
| --- | --- | --- | --- |
| TARAF_UNVAN | Taraf unvanı | party.title_raw | TICARI |
| TARAF_VKN | VKN | party_identifier.VKN | TICARI |
| TARAF_MERSIS | MERSİS no | party_identifier.MERSIS | TICARI |
| TARAF_TCKN | TCKN | party_identifier.TCKN | KISISEL |
| IMZA_TARIHI | İmza tarihi | signature_snapshot.legal_at | TICARI |
| BASLANGIC | Başlangıç | contract_card.valid_from | TICARI |
| BITIS | Bitiş | contract_card.valid_to | TICARI |
| SURE | Süre | contract_card.term | TICARI |
| YENILEME | Yenileme | contract_card.renewal | TICARI |
| TUTAR | Tutar | contract_card.amount | TICARI |
| PARA_BIRIMI | Para birimi | contract_card.currency | TICARI |
| CEZA | Cezai şart | clause.ceza | TICARI |
| SLA | Hizmet seviyesi | clause.sla | TICARI |
| FESIH_BILDIRIM | Fesih bildirimi | clause.fesih_gun | TICARI |
| UYGULANACAK_HUKUK | Uygulanacak hukuk | clause.hukuk | TICARI |
| YETKILI_MAHKEME | Yetkili mahkeme | clause.mahkeme | TICARI |

Süre, yenileme, tutar, para birimi ve madde hedefleri henüz kart sütunu değildir. Kabul bu sütunları yazmaz.

## Açık kararlar

- OCR sağlayıcısı seçilmedi. Kapı `NOT_CONFIGURED` kalır.
- CLM ürünü ve kesin ekran alan adları seçilmedi. `clm_field_map` sürümü değiştirilerek güncellenir.
- Saklama ve imha süresi hukukça tanımlanmadı. Veri sınıfı saklanır; imha tetiklenmez.
- Düşük güven eşiği 0,60 iç modeldir.
- `CT`/`CL` kodları sayfa sırasıdır. Hukuki görüş değildir.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 154 geçti, 0 kaldı, 4 atlandı. Toplam 158.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: `pika` uygulama kilidinde yok, `importorskip` ile atlandı. Broker da yok.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok. Windows PowerShell 5.1 kanıtı değildir.
