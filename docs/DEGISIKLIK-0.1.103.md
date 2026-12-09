# MDORM 0.1.103.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı ve Nexus yazımı yoktur. 0.1.102 durur. Head `0035_karar_oturum` durur. Kaynak katalog sayıları değişmez.

- Karar kimliği imzalı istek oturumundan gelir. Sahte ad, sahte onay ve eksik kimlikten yeni kayıt fonksiyonun içinde reddedilir. Karar denetim zincirine aynı işlemde yazılır.
- Katalog tablolarının uygulama `SELECT` yetkisi resmi grant dosyasındadır. Sağlık, yetki yoksa `hazir` dönmez. Prova yeni paketin yetki dosyasını uygular. 0.1.100 geri dönüşünde de yetki yeniden uygulanır; okunamayan tablo çıkış 2 sayılmaz.
- Denetim, DEL, C1 ve yön karakterleri `422` döner. İçe aktarmada kök ve oturum sahibi zorunludur; yönetici hesabı ve yeniden ayrıştırma noktası reddedilir.
