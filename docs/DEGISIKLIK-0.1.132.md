# MDORM 0.1.132.dev0 değişiklik notu

DEV içindir. Kabul iddiası yoktur. Yeni göç `0059_sentetik_yukleyici`. 0001–0057 durur.

B-131-1: Parti çocukları ebeveyn eşleşmesiyle silinmez. Her çocuk kendi bayrağını, özetini ve doğum damgasını taşır. Özet `party_id` değerini içerir. Uygulama `party_id` sütununu güncelleyemez.

B-131-2: Doğum damgası yalnız gerçekleşen `INSERT` sonrasında yazılır. Çakışan ekleme damgayı değiştirmez. İşaret `xmin` ile bu işlemi ister. `mdorm_sentetik_isaret` yalnız `mdorm_loader` rolündedir.

Bozuk bir sentetik satır tablonun kalanını silmeyi durdurmaz; o satır atlanır ve bayrağı durur. `0056` inişi INSERT yetkisini geri verir; o revizyonda temizlik çalıştırılmaz. `0058` inişi `mdorm_sentetik_satir` EXECUTE kalıntısını da geri alır.

Sır dosyasındaki veritabanı adı `mdorm_dev` ise yük komutu reddedilir. Klasör adı `MDORM-DEV` bu ad değildir.
