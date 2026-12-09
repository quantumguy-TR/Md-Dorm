# MDORM 0.1.131.dev0 değişiklik notu

DEV içindir. Kabul iddiası yoktur. Yeni göç `0058_sentetik_dogum`. 0001–0057 durur.

B-130-1: Uygulama süreci, onaylı gerçek partinin unvanını ve `requested_by` değerini değiştirip `mdorm_sentetik_isaret` ile bayrak yazamaz. Doğum damgası yalnız satır eklenirken yazılır. Temizlik özeti ve damgayı yeniden kontrol eder. Üç onaylı parti ve çocuk satırları kalır.

N-130-1: Temizlik, işaretli `entity_version` satırlarını da siler. Yük, temizle, yeniden yük aynı veritabanında biter.

N-130-2: `SOZLESME_TURU/SENTETIK` başka etiketle duruyorsa yük, etiketi yazmadan ve açık iletiyle geri alınır.

N-130-3: Bağlantı adresleri komutun ortamına yazılmaz. Eksik `--kurulum` kökü çalışma dizinine düşmez.

N-130-4: Duman betiği sahip adresinin veritabanı adını da ister ve `http` şemasını adres üzerinden reddeder.

N-130-5: `0056` inişi uygulama INSERT yetkisini geri verir. O revizyonda `temizle --onayla` çalıştırılmaz.
