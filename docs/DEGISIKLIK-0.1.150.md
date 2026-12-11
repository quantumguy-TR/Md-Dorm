# MDORM 0.1.150.dev0 değişiklik notu

Toplu aktarım ve veri temizliği. Göç var: 0070.

## Karar

11 Aralık 2026: kaynak sistemlerden toplanan ana veri MD-DORM'a maskelenmeden yüklenir, temizlik MD-DORM'da yapılır. Nexus hazırlık yolu (`mdorm.nexus_oku`, maskeli) değişmedi; bu ayrı bir yoldur.

## Ne geldi

- Göç 0070: `aktarim_parti` ve `aktarim_satir` ara tabloları.
- `mdorm/aktarim.py`: dosyayı yükler (CSV; ayraç noktalı virgül, virgül ya da sekme), her satırı denetler, sorunları işaretler, düzeltmeyi ve terfiyi yapar.
- İşaretlenen sorunlar: unvan boş, numara yok, vergi numarası geçersiz, kimlik numarası geçersiz, MERSİS biçimi, tür belirsiz, firma ya da sektör yok ya da tanımsız, aynı numara farklı unvanlarla, aynı unvan farklı numaralarla.
- Aynı numaranın aynı unvanla birden çok firmada geçmesi sorun değildir; terfide tek iş ortağı açılır, firmalar ona bağlanır. Numara sistemde zaten varsa yeni kayıt açılmaz, firma bağı eklenir.
- Terfi dört gözledir: dosyayı yükleyen terfi ettiremez.
- Ekran: Aktarım (`/aktarim`). Sorun türüne göre süzme, satır düzeltme, satır atlama, temiz satırları asıl kayda geçirme. Yalnız kapsamı tüm firmalar olan ana veri birimi hesabı görür ve düzeltir. BT yöneticisi dosyayı yükler ama satırları görmez.
- Komut: `python -m mdorm.cli aktarim yukle --dosya <yol> --kaynak <ad> [--firma <no> --sektor <kod>]`, `aktarim ozet --parti <id>`. Çıktıda yalnız sayılar vardır.
- Denetim izine yalnız sayılar ve değişen alan adları düşer; numara ve unvan düşmez.

## Bilinen sınırlar

- Yalnız iş ortakları. Masraf merkezi, marka ve özel kod sonraki sürümde.
- Benzer unvan (yazım farkı) eşlemesi yok; yalnız birebir normalleştirilmiş unvan karşılaştırılır.
- Yükleme geri alma komutu yok; terfi etmemiş satırlar atlanabilir.
- Adres, telefon, banka hesabı gibi diğer sütunlar `diger` alanında saklanır, asıl kayda taşınmaz.
