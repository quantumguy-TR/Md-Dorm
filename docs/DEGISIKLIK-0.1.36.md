# MDORM 0.1.36.dev0 değişiklik notu

0.1.35 paketinin (`a9c815de72e090bc1233ff3106d47178c89ba509e1f8cbb6c64cd0c771b55f01`) üzerine CLM için salt okunur taraf araması ekler. 0.1.35 incelemesi GEÇTİ. Bu sürüm DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir. Canlı MERSİS ve MERNİS çağrısı yoktur.

## Sözleşme

BP-CLM yeni sözleşme ekranı şirketi ve imza yetkilisini MDORM'dan seçer. Sağlayıcı sözleşmesi `docs/CLM-TARAF-API.md` içindedir.

- `GET /api/v1/taraf/sirketler` şirket döner: `mdorm_id`, unvan, VKN, MERSİS no, MERSİS durumu (`NOT_CONFIGURED`, `MATCH`, `MISMATCH`, `PENDING`) ve `checked_at`, kiracı.
- `GET /api/v1/taraf/sirketler/{id}/yetkililer` yalnız temsil kaydına bağlı kişileri döner. Yetki türü, kapsam, limit ve geçerlilik tarihleri temsil kaydındandır. MERNİS durumu ayrıdır. `MATCH` yetki doğurmaz. TCKN her yanıtta ve denetimde maskelidir.
- `GET /api/v1/taraf/malzeme` mal ve hizmet kodunu kiracı kapsamında arar.

Yazma ucu yoktur. Rol `CLM_OKUYUCU` salt okur ve başka iş uçlarını açmaz. Boş sektör veya boş firma hiçbir kiracıyı görmez. Her çağrı denetlenir. Sayfalama ve dakikalık hız sınırı vardır.

OIDC kapısı durur. DEV'de statik servis belirteci varsayılan kapalıdır. Açılırsa sır dosyasından okunur, günlüğe ve denetime yazılmaz, dosya başkasına açıksa süreç açılmaz. DEV dışında reddedilir. Dosyada kapsam boşsa okuma yine reddedilir.

Göç eklenmedi. Mevcut tablo ve yetki modeli durur.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 173 geçti, 0 kaldı, 4 atlandı. Toplam 177.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: bu koşuda laboratuvar sır dosyası yoktu. Broker ayakta değilken atlanır.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok.

Windows PowerShell 5.1 provası bu koşuda yoktur.
