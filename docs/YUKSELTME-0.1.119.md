# MDORM 0.1.119.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. 0001–0044 göç baytları değişmedi. Yeni göç `0045_yasam_kilit`. Head budur.

0.1.118 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Yaşam aşağı iner

`party.status = AKTIF` yaşamı `aktif` yapmaz. Askı ve pasif bu yazıyla yukarı çıkmaz. Birleştirmede kaybeden pasif kalır. Askı veya pasiften çıkış yalnız `mdorm_yasam_gec` ve CLM yoluyladır. İz ve olay yazılır. Eski dört göz adı değişikliği mevcut durumu korur. `AKTIF` zorlamaz.

İlk aday satırı da iz ve olay bırakır.

## Uygulama rolü

`mdorm_app` şunları doğrudan yazamaz. Hepsi göçün içindedir. BPCLM'de elle `GRANT` veya `REVOKE` yoktur.

- `altin_yasam` ekleme ve güncelleme
- `altin_sozlesme` ekleme
- `istisna_kural` güncelleme. Yayın `mdorm_istisna_yayinla` ile olur. Onaylayan `app_user` kaydıdır ve önerenden farklıdır.
- `approved_by` güncelleme. Yeni satırın ilk değeri durur. Sonraki değişikliği tetik keser.
- Oturum GUC ile eşitlemeyi kapatma yoktur. `pg_trigger_depth` kullanılır.

Fonksiyonlar `SECURITY DEFINER`dır. Kurulum sahibi `CREATEROLE` ise sahip `mdorm_yasam` olur. Değilse fonksiyonlar göç sahibi rolde kalır. İkisi de `mdorm_app` değildir. Windows yükseltmesi göçü çalıştırır. Grant betiği sonunda aynı kısıt yeniden yazılır. Elle geri verilmez.

## Okuma ve dayanak

Yaşam, kapı ve şirket kodu hem rol hem kapsam ister. Vade, kredi limiti ve ERP hesabı yalnız Veri Yönetimi, BT, veri platformu veya `FINANS` rolündedir.

KVKK yasal dayanak `POST /api/v1/taraf/izleme/dayanak` ve `.../onay` ile dört göz ister. Kayıt yoksa TCKN izlemesi `DAYANAK_YOK` döner.

Birleştirmede sağ kalan, kuyruğu açan kişinin seçtiği taraftır. `survivor_id` yazılır.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`.

## Windows

Yeni PowerShell betiği yoktur. `chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur. Kurulumda göç `0045_yasam_kilit` uygulanır. `mdorm_app` hesabına bu nottaki yazma yetkileri elle eklenmez.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 479 geçti, 0 kaldı, 0 hata, 1 atlandı, 480 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme kayıtlı bir zamanlanmış görev değildir. `mdorm_owner` `CREATEROLE` değilse `mdorm_yasam` rolü açılmaz. Fonksiyonlar göç sahibinde kalır.
