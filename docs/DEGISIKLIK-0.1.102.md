# MDORM 0.1.102.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı ve Nexus yazımı yoktur. 0.1.101 durur. Head `0034_karar_kilit` durur. Kaynak katalog sayıları değişmez.

- Gerçek kişi kaydını yalnız KVKK rolü açık görür. Diğer okuma yolları adı ve TCKN maskeler.
- NUL ve denetim karakteri `422` döner. SQL parametreleri gizlenir. CLI ve içe aktarma betiği hata metnine ham kimlik yazmaz.
- Karar ve öneri yalnız tanımlı fonksiyondadır. Uygulama rolü karar satırı ekleyemez ve karar sonrası aday alanını değiştiremez. Öznitelik kararı da aynıdır.
- Geri alma kuyruk doluysa durur. Tekrar anahtarı kiracı kapsamını taşır. Başka kiracıdaki VKN adayı bağlamaz. Reddedilen aday yeniden gönderilebilir.
- İçe aktarma klasörü tam yol ile sınırlanır. Oturum sahibi parametredir. Satır sayımı CSV kaydıdır. Düz metin tamponu sıfırlanır.
