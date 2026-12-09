# MDORM 0.1.53.dev0 değişiklik notu

0.1.52 güvenlik incelemesinin kapanışıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Canlı komut sırası 0.1.52 ile aynıdır. Göç `0019_yetki` denetim izine yetki olayını ekler. `DELETE` yoktur.

## Parola ve oturum

İlk giriş ve parola sıfırlama, API ile birlikte arayüzde de yalnız parola sayfasına ve çıkışa izin verir. Bu hesap kullanıcı yönetimine ve veriye girmez. Parola en az 12 karakterdir ve eskisiyle aynı olamaz. Değiştirme, aynı kullanıcının diğer oturumlarını düşürür. Sıfırlama hepsini düşürür. Arayüz çıkışı CSRF'li POST ister.

## Ağ ve kimlik

Ağ açıkken `/belgeler`, `/docs` ve `/openapi.json` kimlik ister. Sağlık ucu ağ açıkken yalnız `durum` döner. Ortam, sürüm ve sentetik bilgisi oturumla görünür. Kilitli hesap ile bilinmeyen kullanıcı aynı 401 yanıtını alır. Kilit yalnız denetime yazılır. Bilinmeyen kullanıcıda da bcrypt karşılaştırması yapılır. Kimlik kontrolü 422 doğrulamasından önce gelir.

BT yöneticisi başka BT yöneticisi açamaz, yetki yükseltemez ve kendi rolünü değiştiremez. Yönetici rolü yalnız mevcut bir yöneticiden gelir. Bu denemeler denetime düşer.

Boş sektör veya boş firma hiçbir kayıt görmez. Tüm kiracılar için açık kapsam `tum` / `tum` olmalıdır. Yerel hesaplar boş açılır.

`-Program` zorunludur ve kurulumun `.venv` Python'una eşit olmalıdır. Sistem Python'u reddedilir. `-SertifikaPfx` sertifika ve anahtarı ayırır, istemci için `.crt` üretir. Geri alma başarısız olursa şifresiz `yerinde-geri.dump` kalmaz.

HSTS `includeSubDomains` taşımaz. Dinleme bir LAN IP'si veya tek sunucu adıdır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 226 geçti, 0 kaldı, 4 atlandı. Toplam 230. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. 77/77 matrisi ve dört göz taraması geçti.
