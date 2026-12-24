# MDORM 0.1.174.dev0 değişiklikleri

Fark kipinde (`--fark`) hareket tarihleri artık karşılaştırmaya girmez. Logo her dökümde son hareket tarihini ilerletiyor; 24.12 dökümünde yalnız bu yüzden binlerce malzeme ve finans kartı "değişmiş" görünüyordu.

- Yalnız `son_hareket` (finans) ya da `son_hareket_tarihi` (malzeme) değiştiyse satır yeni partiye yazılmaz. Önceki satırın ham verisindeki bu alan yerinde güncellenir; durumu, düzeltmesi ve terfisi korunur. Böylece hareketsizlik denetimi en son tarihle çalışır.
- Başka bir alan da değiştiyse satır eskisi gibi `degisen` sayılır.
- Komut çıktısındaki `fark` sayılarına `hareket` eklendi: ayni, hareket, degisen, yeni, eskiyen, kaynakta_yok.
- Göç yok.
