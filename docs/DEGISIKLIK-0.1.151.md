# MDORM 0.1.151.dev0 değişiklik notu

Toplu aktarım: masraf merkezi ve özel kod listeleri. Göç var: 0071.

- Göç 0071: `aktarim_kod` ara tablosu; `aktarim_parti.veri_seti` sütunu (`is_ortagi`, `masraf_merkezi`, `ozel_kod`).
- Komut: `python -m mdorm.cli aktarim yukle-kod --veri-seti masraf_merkezi|ozel_kod --dosya <yol> --kaynak <ad> [--firma <no>] [--sektor-yer]`.
  Beklenen başlıklar Nexus taramasındaki gibidir: masraf merkezi `CODE;DEFINITION_;SPECODE;aktif;firma_no`, özel kod `CODETYPE;SPECODETYPE;SPECODE;DEFINITION_;firma_no`.
- İşaretlenen sorunlar: kod boş, ad boş, firma tanımsız, aynı firmada kod tekrarı, aynı kodun firmalar arasında farklı adı, aynı adın aynı firmada farklı kodları; `--sektor-yer` verilirse kodun `NN.NNNN` biçimi.
- Ekran: Aktarım altında "Masraf merkezleri ve özel kodlar" (`/aktarim/kodlar`): sorun türüne göre süzme, düzeltme, atlama. Yetki iş ortaklarıyla aynıdır.

## Bilinen sınırlar

- Asıl tablolara terfi yok. Masraf ağacının ve özel kod sözlüğünün hedef modeli kararlaştırılınca eklenir.
- Masraf merkezlerinde üst kod toplanmadı; ağaç kurulamaz.
- Marka dosyası yok: Logo'da marka tablosu taranan firmalarda boş.

## İş ortağı aktarımında düzeltmeler

- "Aynı unvan farklı numaralarla" denetimi yalnız tüzel kişilere uygulanır; adaş gerçek kişiler sorun sayılmaz.
- Terfi her basışta en çok 5.000 iş ortağı geçirir; kayıt kodu sırası işlem başında bir kez alınır (büyük dosyada her kayıt için tablo taraması yapılmaz).
