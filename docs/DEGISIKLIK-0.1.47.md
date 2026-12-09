# MDORM 0.1.47.dev0 değişiklik notu

0.1.46 incelemesinin kapsam artığıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. `0014_uretim` üzerinden `0015_dortgoz` yükselir. Yeni tablo yoktur.

## Dört göz

`/v1/anaveri/lokasyonlar` ve `/v1/anaveri/taraf-rolleri` artık `create_master` / `approve_master` yolundadır. Kayıt `TASLAK` kalır, `entity_version` yazılır, yazan kendi satırını onaylayamaz. Eski taraf oluşturma yolu rolü doğrudan yazar; eksik `id` tetikleyici doldurur ve durum `ONAYLI` kalır. Yeni ana veri ucu bu kısayolu kullanmaz.

## Kapsam

`tests/test_anaveri_matrisi.py` 77 hücrenin her biri için tabloyu, OpenAPI yolunu, uygulama yönlendiricisini ve o yolu gerçekten çağıran adlı testi arar. Eksik olan düşer.

- A1 `GET /v1/anaveri` dizinidir. Tablo `entity_version`.
- F3 `GET /api/v1/taraf/kisiler`. Yalnız gerçek kişi. TCKN maskelidir. MERNİS durumu yetki değildir.
- M3 `GET/POST /v1/sozlesmeler`, `GET /v1/sozlesmeler/{id}` ve `POST .../onayla`. Süzgeç `durum`, `tur`, `taraf`, `q`. Onay kartı `KAPI1_BEKLIYOR` kapısına bırakır. Yazan onaylayamaz.
- J3 `/v1/anaveri/ik-pozisyon`, J4 `/v1/anaveri/egitim-katalogu`, J5 `/v1/anaveri/rotasyon`, J6 `/v1/anaveri/bordro-referans`.
- L4 testi `/v1/anaveri/malzeme` çağırır. Marka testi katalogdaki on iki adı API yanıtında arar.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 206 geçti, 0 kaldı, 4 atlandı. Toplam 210. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok.
