# MDORM 0.1.28.dev0 değişiklik notu

Bu paket 0.1.27 tabanının üzerine sözleşme entegrasyon taslağını ekler. Üretim, UAT ve 86 madde kabulü değildir. Canlı makine, Nexus, CLM, devlet servisi, e-Devlet, SOAP ve kazıma yoktur. Yalnız sentetik test vardır.

0.1.1 sözleşme taslağı arşivi yükseltme paketi değildir. Taban, doğrulanan 0.1.27 arşividir. 0.1.0 betikleri ve `0004_sozlesme` göçü kopyalanmadı. Yeni göç `0008_zincir` sonrasında `0009_sozlesme_taslak` olur.

## 0.1.27 verisinden 0.1.28'e göç

`alembic upgrade head` 0009'u uygular. `contract_card` düşürülmez. `company_party_id` eklenir ve yalnız `party` tablosunda karşılığı olan `party_a` ile doldurulur. Karşılığı olmayan eski taraf boş kalır; bu sütuna zorlamalı yabancı anahtar konmadı. Kapı durumları ve sürüm değişmez. Yeni sözleşme `company_party_id` alanını `party_a` ile yazar.

`contract_clause.library_code` boş kalabilir. Eski madde satırları durur.

Yeni tablolar: `contract_type`, `clause_library`, `contract_type_clause`, `representation_authority`, `representation_member`, `representation_cancel`, `material_source_code`, `contract_material_line`, `signature_snapshot`, `verification_observation`, `integration_message`. Taksonomi göç sırasında kendiliğinden yüklenmez. `import_taxonomy` aynı kaynağı yeniden yazınca sayılar değişmez.

`alembic downgrade 0008_zincir` yeni tabloları ve iki yeni sütunu kaldırır. 0008'de yazılmış sözleşme kartı, kapıları ve taraf kimlikleri durur. İmza anı bu geri almada silinir; kart silinmez.

Windows betikleri, `tool_pin`, `app.launch`, `mdorm_guard`, 0005–0008 ve `deploy/sql/02_grant_app.sql` bu sürümde yeniden yazılmadı. Kur betiğindeki sürüm dizesi `0.1.28.dev0` oldu. 0.1.27 Windows provası bu oturumda yeniden koşulmadı. PowerShell 5.1 çalıştırılmadı.

## Kodda olan

- Şirket ve gerçek kişi mevcut `party` kaydındadır. MERSİS ve MERNİS taşıması yoktur.
- Temsil ve imza yetkisi ayrı kayıttır: dayanak, kapsam, limit, tarih, münferit veya müşterek. İptal, yetki satırını güncellemez; ayrı ekleme kaydıdır.
- Malzeme kodu kaynak, kiracı, mal veya hizmet ve sürüm ile ayrılır. SKU eşlemesi yapılmış sayılmaz.
- Kimlik MATCH yetki vermez. Sentetik MATCH resmi kanıt olamaz. Sağlayıcı varsayılanı `NOT_CONFIGURED`dır ve ağ kodu yoktur.
- Mühür, yetkinin şirketini sözleşmenin şirket tarafıyla karşılaştırır. Eşleşmezse `KAPSAM` ile reddeder. Kimlik durumu çağıranın verdiği alandan değil, kayıtlı doğrulama gözleminden gelir. Gözlem yoksa `NOT_CONFIGURED` yazılır.
- İmza anı eklenir ve güncellenemez. Mühür kapıları geçirmez ve durumu `YURURLUKTE` yapmaz. Hukuk kapısı açık kalır.
- Nexus önerisi yazmaz. CLM olayı uygulanmaz.
- Sözleşme türü kataloğu 28 tür, madde kütüphanesi 67 madde, tür×madde matrisi 786 satırdır. Kaynak SHA-256 `1da6f4ad53e3aa99937740440fbb0a8507a5c8ed6fc2ee26651c2dcb45773fcf` kayıtlıdır. `CT` ve `CL` kodları sayfa sırasındandır. `contract_card.type_code` mevcut `SOZLESME_TURU` kataloğuna bağlanır. Madde, kütüphane koduna bağlanabilir.
- Türün matris satırlarında olup sözleşmede olmayan maddeler `REVIEW` uyarısıdır. `karar` her zaman yanlıştır. Taraf rolleri türe göre karşılaştırılır. Hukuki dayanak metni bilgidir; hukuki görüş değildir.

## Kodda olmayan

- Resmi MERSİS veya MERNİS taşıması, e-Devlet ve SOAP.
- Seçilmiş bir CLM ürünü ve olayın ana veriye uygulanması.
- Malzeme kodunun `product` veya SKU ile bağlanması.
- Elektronik imzanın geçerlilik kontrolü. Mühür bunu `KONTROL_EDILMEDI` bırakır.
- Bu akışta canlı Nexus okuması. Nexus yazması açılmaz.
- CloudEvents veya olay haritasının etkinleştirilmesi. Harita taslaktır ve `mdorm` alanı boştur.
- MERSİS biçim kontrolü. VKN ve TCKN biçimi `REVIEW` döner, `MATCH` olmaz.

## Öneri

- 18726 adayının kapatılması Windows operatör adımıdır. Bu oturum onu çalıştırmaz. Canlı 0.1.3, 8000, 8741 ve 55432'ye dokunulmaz.
- 0.1.28 için ayrı bağımsız inceleme ve Windows kopya provası olmadan kurulum onaylı sayılmaz.
- Matriste ayrı bir isteğe bağlı kolonu yoktur. Her matris satırı o tür için kontrol listesi sayıldı. Hukuk bunu zorunlu madde listesi olarak onaylamadı.

## Açık kararlar

- `CT` ve `CL` kodları yasa veya kurum kodu değildir.
- Temsil alanları iç modeldir. Kurumsal yetki belgesi şeması seçilmedi.
- Olay eşlemesi taslaktır. Kimlik sağlayıcı kararı A-03 durur.
- `company_party_id` eski bozuk tarafta boş kalabilir. Bunu reddeden bir göç kuralı yazılmadı.
- Malzeme kodu ile mal kartı ayrıdır.

## Bu konaktaki test

PostgreSQL 16, ICU `tr-TR`, `mdorm_test` ve `mdorm_migrate`.

`pytest tests`: 148 geçti, 1 kaldı, 3 atlandı. Toplam 152.

Kalan: `tests/test_rabbit_lab.py`. Bu konakta `rabbitmq-server` yok. Hata `pika.exceptions.AMQPConnectionError`. 0.1.28 değişikliğinin sonucu değildir. Broker kurulmadan geçti sayılmaz.

Atlanan ve geçti sayılmayan üç test, PowerShell olmadığı için durdu:

- `tests/test_launch_port.py`
- `tests/test_pinned_pipeline.py`
- `tests/test_stamp_bridge.py`

0008 verisinin 0009 sonrası durması ve 0008'e geri alınınca kartın kalması `tests/test_migration_0128.py` ile koşuldu. Şirket uyuşmazlığı ve çağıran kimlik durumunun yok sayılması `tests/test_clm_offline.py` içindedir. 28, 67 ve 786 sayıları ile matrisin katalogda karşılığı aynı dosyada doğrulanır.
