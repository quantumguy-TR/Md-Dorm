# MDORM 0.1.43.dev0 değişiklik notu

0.1.42 paketi üzerine küçük bir laboratuvar düzeltmesidir. DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Sürüm numarası paketle birlikte 0.1.46.dev0 olarak dondu; bu not 0.1.43 davranışını ayırır.

## Erlang çerezi

İkinci `Baslat`, `Durdur` sonrası sahip-okuma ACL'li `.erlang.cookie` dosyasını yeniden yazamıyordu. Teslimat denemesi `AMQPConnectionError` ile düşüyordu.

`Baslat` artık `mdorm.rabbit_lab cerez` kararını kullanır. Çerez varsa, geçerliyse ve yalnız sahibine okuma açıksa yeniden yazılmaz. Değilse sahip için geçici `(M)` verilir, çerez geçici dosyaya yazılır, atomik değişir ve ACL yine sahip `(R)` olur. Everyone (`S-1-1-0`), Users (`S-1-5-32-545`) ve Authenticated Users (`S-1-5-11`) eklenmez. `Durdur` çerez dosyasını silmez.

## Bu konaktaki test

`test_baslat_durdur_baslat_cerezi_korur` ve betik metin testi geçti. Windows'ta ikinci `Baslat` bu pakette yeniden prova edilmedi.
