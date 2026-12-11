# MDORM 0.1.152.dev0 değişiklikleri

- Toplu terfi yavaşlığı giderildi. `mdorm_satir_dogum_yaz` tetikleyicisi her yeni satırda (iş ortağı, kimlik, firma bağı ve diğer izlenen tablolar) tablonun tamamını tarayıp satırı arıyordu; eklenen satır sayısı büyüdükçe her ekleme uzuyordu (karesel). Yeni satır artık `ctid` ile doğrudan okunur. Kaydedilen değerler aynıdır.
- Göç 0072_dogum_hizi.
