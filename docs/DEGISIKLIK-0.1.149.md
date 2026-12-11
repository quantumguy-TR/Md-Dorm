# MDORM 0.1.149.dev0 değişiklik notu

Parolayla giriş yapan hesaplara kural yazma ve kural onaylama rolleri verilebilir. Göç var: 0069.

## Neden

Sentetik giriş kapatıldıktan sonra `KURAL_SAHIBI` ve `BAGIMSIZ_GOZDEN_GECIREN` rollerini taşıyan hiçbir hesap açılamıyordu; kural ekranı hiçbir hesapla kullanılamıyordu.

## Ne değişti

- Göç 0069: `mdorm_kullanici_ac` ve `mdorm_kullanici_rol` işlevlerinin rol listesine `KURAL_SAHIBI` ve `BAGIMSIZ_GOZDEN_GECIREN` eklendi.
- `mdorm/hesap.py`: iki yeni rol anahtarı, `kural_yazar` (pozisyon `POZ-KURAL-YAZAR-01`) ve `kural_onay` (pozisyon `POZ-KURAL-ONAY-01`). `kural_onay` ayrıcalıklı sayılır: hesap açarken verilemez, "Rol ver" ile teslim alan ikinci kişiyle verilir.
- Kullanıcılar ekranı: hesap açma formunda Yazar, İş okuma, Kural yazarı; rol verme formunda Kural yazarı ve Kural onaylayıcı. Hesap açma formundaki "Onaylayıcı" seçeneği kaldırıldı, çünkü sunucu onu zaten reddediyordu.
- Kural yazarı kendi kuralını yayımlayamaz; onay ve yayım kural onaylayıcıdadır (değişmedi, sınandı).

## Bilinmesi gereken

Kural görevini görebilmek için hesabın kapsamı gerekir. Kapsamsız kurallar için kapsam `tum/tum` olmalıdır.

## Sınama

`tests/test_kural_rolleri.py` (3 test).
