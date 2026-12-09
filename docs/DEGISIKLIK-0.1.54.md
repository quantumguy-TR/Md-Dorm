# MDORM 0.1.54.dev0 değişiklik notu

Yerel hesabın kapsamı artık kullanıcıya bağlıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Canlı komut sırası 0.1.52 ile aynıdır. Üzerine ilk kullanıcıları kapsamıyla açma adımı gelir. Göç `0020_kapsam` kapsam çiftlerini ekler. `DELETE` yoktur. Kapsam kapatma pasifleştirmedir.

## Kapsam

Her kullanıcının sektör ve firma çiftleri vardır. Tüm kiracılar yalnız `tum` / `tum` ile açılır. Oturum bu çiftleri taşır. Boş kapsam hiçbir taraf veya ürün görmez. Kapsam dışı yazma 403, kapsam dışı onay 404 döner.

Kapsamı yalnız BT yöneticisi verir. Yönetici kendine iş rolü veya kapsam veremez ve iş verisini görmez. Her değişiklik denetime yazılır.

Geçici parola arayüzde bir kez gösterilir ve ilk girişte değiştirilir. Sıfırlama yanıtındaki `gecici` alanı da yalnız o yanıtta döner, denetime ve günlüğe yazılmaz.

## Ağ

Ağ açıkken `/docs/oauth2-redirect` kimlik ister. Doğrudan güvenlik duvarı çağrısında `-IzinliAg` zorunludur. `LocalSubnet` sessiz varsayılan değildir.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 229 geçti, 0 kaldı, 4 atlandı. Toplam 233. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. 77/77 matrisi ve dört göz taraması geçti.
