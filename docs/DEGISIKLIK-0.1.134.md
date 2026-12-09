# MDORM 0.1.134.dev0 değişiklik notu

DEV içindir. Kabul iddiası yoktur. Yeni göç `0061_sentetik_ebeveyn`. 0001–0057 durur.

B-133-1: `list_code` ve `value_code` kilitlidir. Katalog satırı silme koruması taşır. Uygulama `SOZLESME_TURU/SENTETIK` kodunu takas edemez.

B-133-2: Kendi bayrağı tutmayan satır ebeveyn bayrağını devralmaz. Silme, satırın kendi doğum kimliği, `xmin` ve `ctid` değerine bakar. `bom_line` üzerinde sahip ve yükleyici takası gerçek satırı bırakır.

B-133-3: `0060` inişi bayrak işlevini 0058 gövdesine döndürür, sonra `dogum_satir` kolonunu düşürür. Head'den `0059` inişi doğrudan `0059` kurulumuyla aynı şemayı verir ve o revizyonda temizlik çalışır.

Canlı DEV veritabanı adı `mdorm_dev` olabilir. `postgres` ve `PROD` adları ile `MDORM_ENV=PROD` reddedilir. Düz HTTP açılmaz. Sahneleme dumanı `mdorm_dev` adını reddetmeye devam eder.

0.1.132 bayrağında satır doğum kimliği yoktur; o paketten yükselmeden önce temizlik çalıştırılır. `0056` inişi INSERT yetkisini geri verir; o revizyonda temizlik çalıştırılmaz.
