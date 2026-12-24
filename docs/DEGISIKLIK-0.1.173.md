# MDORM 0.1.173.dev0 değişiklikleri

Toplu aktarıma fark kipi eklendi (`--fark`). Kaynaktan (Logo) yeni bir döküm alındığında bütün satırlar yeniden incelemeye girmez; ana veri biriminin yaptığı düzeltme, atlama ve terfiler korunur.

- `aktarim yukle`, `yukle-kod`, `yukle-uretim`, `yukle-finans`: `--fark` seçeneği. Göç yok.
- Karşılaştırma anahtarı: iş ortağında firma + kart kodu; kod listelerinde veri seti + firma + tür + kod + üst kod. Karşılaştırma anahtarın en son yüklenen hâliyle yapılır.
- Aynı satır yazılmaz. Yeni satır olağan yolla yazılır.
- Değişen satır yazılır. Önceki hâli dokunulmamış bekleyen bir satırsa (TEMİZ ya da SORUNLU, düzelten yok) `ATLANDI` olur ve yerini yeni hâli alır. Önceki hâli asıl kayda geçmişse ya da düzeltilmişse ona dokunulmaz; yeni satır `KAYNAKTA_DEGISTI` işaretiyle SORUNLU olur. İşaret, satır ekrandan kaydedilince kalkar.
- Önceki yüklemede olup yeni dökümde olmayan satırlar yalnız sayılır (`kaynakta_yok`), silinmez.
- Komut çıktısında ve denetim izinde `fark` sayıları: ayni, degisen, yeni, eskiyen, kaynakta_yok.
- Sınır: terfi var olan iş ortağı kartının unvanını ya da başka alanlarını güncellemez (değişmedi). `KAYNAKTA_DEGISTI` satırlarında asıl kaydın düzeltilmesi ana veri biriminin kararıdır. Satırlar arası denetimler (aynı numara farklı unvan vb.) yalnız yeni partinin içinde çalışır.
