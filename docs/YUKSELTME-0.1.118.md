# MDORM 0.1.118.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. 0001–0043 göç baytları değişmedi. Yeni göç `0044_yasam_esleme`. Head budur.

0.1.117 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Yaşam eşlemesi

0040 her mevcut tarafı `aktif` yazmıştı. 0044 bunu düzeltir. Finans kapısı satır yoksa veya taraf yoksa reddeder. Varsayılan `aktif` yoktur.

Eşleme:

- `TASLAK` -> `aday`
- `ONAY_BEKLIYOR` -> `dogrulanmamis_aday`
- `BLOKE` -> `askida`
- `PASIF` ve `ARSIV` -> `pasif`
- `AKTIF` ve `altin_sozlesme` bağı varsa -> `aktif`
- `AKTIF` ve sözleşme bağı yoksa -> `aday`
- Tanınmayan durum -> `aday`

Eski dört göz onayı sözleşme bağlamadan yaşamı `aktif` yapmaz. Aktiflik tetiği sözleşme satırı ve `approved_by` ister. Uygulama rolü bunlarsız `aktif` yazamaz. İstisna `YAYINDA` olamaz; onaylayan boşsa veya önerenle aynıysa tetik düşer.

Yaşam yazılınca `party.status` aynı işte güncellenir. Taraf durumu yazılınca yaşam yukarıdaki eşlemeyle güncellenir. Kapı `party.status` okumaz.

## Yetki

Boş kapsam yaşam, kapı ve şirket kodunu göremez. Şirket kapsamı yalnız kendi şirket kodunu görür. `701` hesabı `702` kaydını okuyamaz. Olay dağıtımı ve izleme yalnız `BT_YONETICISI` veya `VERI_PLATFORMU` rolündedir.

## Olay ve izleme

Dağıtıcı `SELECT ... FOR UPDATE SKIP LOCKED` kullanır. Her uç `olay_teslim` satırında izlenir. CloudEvents zamanı olayın oluşma anıdır. İmza dosyasının ACL hatası `403` ve `ACL` döner. `MDORM_OLAY_UC_IZIN` varsayılan boştur; boş liste hiçbir uca göndermez.

`MDORM_IZLEME_TCKN` açık olsa da `izleme_kvkk_dayanak` tablosunda geçerli bir metin yoksa iş `DAYANAK_YOK` döner ve gerçek kişiyi taramaz.

Birleştirme kendine yapılamaz. Sağ kalan, kayıt zamanı daha eski olan taraftır. Bölme, kaynak tarafın sektör ve şirket kodunu kullanır.

İstisna, tutarı kapsayan en dar eşiği seçer. Eşit eşikte yüksek sürüm, sonra küçük kimlik kazanır. Eşik kodda yoktur.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`.

## Windows

Yeni PowerShell betiği yoktur. `chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 477 geçti, 0 kaldı, 0 hata, 1 atlandı, 478 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme kayıtlı bir zamanlanmış görev değildir. `party.status` değeri `AKTIF` olan ve sözleşmesi olmayan tarafın yaşamı `aday` kalır; eski onay durumu silinmez.
