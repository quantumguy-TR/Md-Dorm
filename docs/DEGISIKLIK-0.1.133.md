# MDORM 0.1.133.dev0 değişiklik notu

DEV içindir. Kabul iddiası yoktur. Yeni göç `0060_sentetik_kimlik`. 0001–0057 durur.

B-132-1: Bayrak satırın değişmez doğum kimliğini, `xmin` ve `ctid` soyunu ve doğum sütunu dışındaki sütunların özetini taşır. Doğum kimliği eklemeden sonra yazılır ve güncellemede donar. Uygulama `id`, `code`, doğal anahtar ve parti çocuk anahtarlarını yazamaz. Takas edilen gerçek satır `temizle --onayla` ile silinmez.

Canlı DEV veritabanı adı `mdorm_dev` olabilir. `kuru`, `yukle`, `temizle` ve `onayla` bu ada karşı çalışır. `postgres` ve `PROD` reddedilir. Düz HTTP açılmaz. Sahneleme dumanı `mdorm_dev` adını reddetmeye devam eder.

Eski bayrakta satır doğum kimliği yoktur; yükseltmeden önce 0.1.132 temizliği çalıştırılır. Aynı anahtarla yeniden oluşan satırın bayrağı `bayat` ile kalkar, satır durur. `0056` inişi INSERT yetkisini geri verir; o revizyonda temizlik çalıştırılmaz. `0059` inişi bilet denetimini 0039 gövdesine döndürür ve yükleyicinin doğum işlevi EXECUTE kalıntısını geri alır.
