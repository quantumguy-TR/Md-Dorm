# MDORM 0.1.58.dev0 yükseltme notu

DEV/test içindir. Üretim, UAT veya 86 madde kabulü değildir. Canlı komut sırası 0.1.52 ile aynıdır. Yeni göç yoktur. Zincir `0001_wp00` … `0021_lokasyon` olur. `0018_hesap` yerel kullanıcıyı, `0019_yetki` denetim olayını, `0020_kapsam` sektör ve firma çiftlerini ekler. `0021_lokasyon` lokasyon ve organizasyon birimine `scope_sektor` ve `scope_firma` ekler. Lokasyon, `party_id` doluysa bağlı tarafın kapsamından doldurulur. Tarafsız eski lokasyon ve eski organizasyon satırı boş dizi kalır; bunları yalnız `tum` / `tum` görür. Yeni yazma tek çiftten ya da bağlı taraftan damgalanır. Geri alma bu dört sütunu düşürür. Satır silinmez. Yeni `GRANT` yoktur. `DELETE` yetkisi yoktur. Canlı köke bu dosyayı okumadan bağlanılmaz.

Yazma yolları sektör ekseninde kesişmez. SKU, lokasyon, organizasyon, müşteri paketi ve ana veri oluşturma ile güncelleme, aynı sıradaki sektör/firma çiftini ister. Birden çok çifti olan yazar, bu çiftlerin çaprazını yazamaz.

`Goc-MDORM.ps1` göçten sonra kapsamı boş lokasyon ve organizasyon kodlarını yazar. Prova JSON'u bu sayıları ve kodları taşır. Unvan ve kişi alanı yoktur. `Yukselt-Canli.ps1` aynı envanteri çıktıya basar. Bu kayıtları yalnız `tum` / `tum` görür. BT veya `tum` / `tum` yöneticisi `POST /v1/bos-kapsam/{tur}/{row_id}` ile atama açar. Onay `POST /v1/approvals/{task_id}/decision` ucundadır. Açan kendi talebini onaylayamaz.

Boş kapsam hiçbir onay görevini görmez ve onay isteği 404 döner. Atanmış olmak kapsamı aşmaz. Ana veri listeleri kapsama göre süzülür. Lokasyon, organizasyon, müşteri paketi, DSAR gecikmesi ve karar izi sektör/firma çiftiyle süzülür. `GET /alanlar` aynı süzgeci kullanır. A kapsamı B'nin lokasyonunu görmez ve onaylayamaz. Sözlük, sağlık, OpenAPI ve kimlik formları kiracı kaydı taşımaz; kapsam taramasında gerekçeleri yazılıdır. SIEM aktarımını yalnız BT ve tam yetkili denetim görür.

Sır dosyaları (ilk yönetici parolası, sertifika anahtarı, yedek anahtarı ve kurulum oturum sırrı `mdorm-dev.env`) Windows'ta chmod ile kapanmaz. Erişim listesi yalnız sahip, SYSTEM ve Administrators okur. POSIX'te kip 0600 durur.

## Ön koşullar

Kurulum manifestosu `install-manifest.json` şunları taşır: `urun` = `mdorm`, `ortam` = `DEV`, `kok` kurulum kökü, `port` = `8741`. Sır dosyasındaki uygulama veritabanı adı `mdorm_dev` olmalıdır. Manifestoda `veritabani` varsa o da `mdorm_dev` olur.

Son 24 saatte şifreli yedek alınır. Anahtar `MDORM_BACKUP_KEY` kurulum sırındadır ve profilde `MDORM-STAGE\secrets\backup.key` olarak kalır. Dosya yalnız sahip tarafından okunur. Değer günlüğe yazılmaz.

Yedek, yeni bir `mdorm_restore_` kopyasında `Goc -Mod klon` ile `0021_lokasyon` olana kadar açılır. Bu prova JSON olarak saklanır:

```json
{
  "yedek_sha256": "<dump.aes sha256>",
  "alinan": "<UTC saat dilimli zaman>",
  "veritabani": "mdorm_restore_canli54",
  "alembic": "0021_lokasyon",
  "goc": true,
  "bos_kapsam": {
    "lokasyon_sayisi": 0,
    "lokasyon_kodlari": [],
    "org_sayisi": 0,
    "org_kodlari": []
  }
}
```

## Komut sırası

Onay metni aynen şudur: `MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741`

```text
deploy\windows\Yedek-Veritabani.ps1 -RuntimeRoot <kurulum> -PgRoot <pg> -Database mdorm_dev
deploy\windows\GeriYukle-Kopya.ps1 -RuntimeRoot <kurulum> -PgRoot <pg> -BackupFile <backup>\db-....dump.aes -CopyName mdorm_restore_canli54
deploy\windows\Goc-MDORM.ps1 -Mod klon -Database mdorm_restore_canli54 -RuntimeRoot <kurulum> -PgRoot <pg>
deploy\windows\Yukselt-Canli.ps1 -YerindeYukselt -RuntimeRoot <kurulum> -PgRoot <pg> -WorkspaceRoot <profil>\MDORM-STAGE -StagingRoot <yeni paket> -BackupFile <backup>\db-....dump.aes -ProvaDosyasi <prova.json> -OnayMetni "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
```

Betik sırayı kendisi uygular: durdur, kod kaplaması, yerinde göç, yetki, başlat, sağlık. `8741` ve `mdorm_dev` ancak manifesto `yerinde_yukseltme` alanını taşıdıktan sonra kabul edilir.

## Geri alma

Sağlık kontrolü düşerse betik `GeriAl-Yerinde.ps1 -YerindeGeriAl` çağırır. Bu, kod envanterini ve `mdorm_dev` veritabanını alınan yedeğe döndürür, önceki manifestoyu yerine koyar. Aynı onay metni olmadan canlı veritabanına yazılmaz. Anahtar yazdırılmaz. Geri alma başarısız olursa `yerinde-geri.dump` şifrelenip silinir. Düz metin döküm diskte kalmaz. Dosya varken yalnız sahip okur.

Elle geri alma da aynı betiktir:

```text
deploy\windows\GeriAl-Yerinde.ps1 -YerindeGeriAl -RuntimeRoot <kurulum> -PgRoot <pg> -WorkspaceRoot <profil>\MDORM-STAGE -BackupFile <backup>\db-....dump.aes -OncekiManifest <backup>\yerinde-onceki-manifest.json -OnayMetni "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
```

Yerinde yükseltmenin kendisi güvenlik duvarına, PATH'e, hizmete ve kayıt defterine dokunmaz. `C:\TEMP` kullanılmaz.

## Ağa açma

Yerinde yükseltme bittikten sonra dinleme adresi hâlâ `127.0.0.1` dir. `0.0.0.0` yalnız `-SifirAg` ile istenir. Kimlik doğrulama ve HTTPS yoksa açılış reddedilir.

`-Program` zorunludur ve kurulumun `.venv\Scripts\python.exe` dosyasına eşit olmalıdır. Sistem Python'u reddedilir.

Sertifika profil altında `MDORM-STAGE\secrets` içine yazılır. Anahtar yalnız sahip tarafından okunur. Windows sertifika deposuna ve kayıt defterine yazılmaz. `-SertifikaPfx` kurum paketinden `mdorm.crt` ve `mdorm.key` çıkarır. PFX parolası varsa `MDORM_PFX_SIFRE` ortamındadır ve yazdırılmaz.

```text
deploy\windows\Sertifika-MDORM.ps1 -SunucuAdi <sunucu> -LanIp <sunucu LAN IP>
deploy\windows\AgaAc-MDORM.ps1 -InstallRoot <kurulum> -DinlemeAdresi <sunucu LAN IP> -IzinliAg <CIDR listesi> -Program <runtime>\.venv\Scripts\python.exe
deploy\windows\Durdur-MDORM.ps1 -RuntimeRoot <kurulum>
deploy\windows\Baslat-MDORM.ps1 -RuntimeRoot <kurulum> -PgRoot <pg> -Port 8741 -Database mdorm_dev
```

Doğrudan `GuvenlikDuvari-MDORM.ps1` çağrısında `-IzinliAg` zorunludur. `LocalSubnet` sessiz varsayılan değildir.

Güvenlik duvarında yalnız `MDORM-8741-SirketAgi` eklenir: gelen TCP `8741`, uzak adres verilen CIDR listesi, profil Domain ve Private, program yolu MDORM Python'u. Public profil yoktur. Eklemeden önce ve sonra bu kuralın dökümü `backup\firewall-onceki.txt` ve `backup\firewall-sonraki.txt` dosyalarına yazılır.

HSTS `max-age=31536000; includeSubDomains` olur.

## İlk yönetici ve istemci

Parola betik tarafından üretilir, günlüğe ve ekrana yazılmaz. Dosya `MDORM-STAGE\secrets\ilk-yonetici.txt` olur ve yalnız sahip okur. İlk girişte parola değiştirilir. Parola en az 12 karakterdir ve eskisiyle aynı olamaz. Değiştirme veya sıfırlama, aynı kullanıcının diğer oturumlarını düşürür. Zorunlu değişiklik bitene kadar hesap yalnız parola sayfasını ve çıkışı kullanır.

```text
deploy\windows\Ilk-Yonetici.ps1 -InstallRoot <kurulum> -Kullanici <yonetici>
```

İlk yönetici girdikten sonra yazar, onaylayıcı ve iş okuma hesapları kapsamlarıyla açılır. API geçici parolayı JSON'a yazmaz; tek kullanımlık bilet döner ve bir kez okunur. İlk girişte parola değiştirilir. Aynı iş sunucuda da yapılır. Parola dosyaya yazılır, ekrana dökülmez.

```text
deploy\windows\Ilk-Yonetici.ps1 -Islem Kullanici-Ekle -InstallRoot <kurulum> -Kullanici <yazar> -Rol yazar -Sektor 04 -Firma 702
deploy\windows\Ilk-Yonetici.ps1 -Islem Kullanici-Ekle -InstallRoot <kurulum> -Kullanici <onayci> -Rol onaylayici -Sektor 04 -Firma 702
deploy\windows\Ilk-Yonetici.ps1 -Islem Kullanici-Ekle -InstallRoot <kurulum> -Kullanici <okur> -Rol is_okuma -Sektor tum -Firma tum
```

Boş kapsam hiçbir taraf veya ürün görmez. Tüm kiracılar yalnız `tum` / `tum` ile açılır. Yönetici kendine iş rolü veya kapsam veremez.

İstemci adresi `https://<sunucu>:8741/` dir. İstemci bilgisayarda `mdorm.crt` kullanıcının Güvenilen Kök Sertifika Yetkilileri deposuna alınır. Bu işlem sunucuda çalıştırılmaz. Sertifika Yöneticisi'nde (`certmgr.msc`) Güvenilen Kök Sertifika Yetkilileri altına aktarın. Entra bu pakette bağlı değildir.

Yönetici, kullanıcı ekranından yazar, onaylayıcı veya iş okuma hesabı açar. Başka BT yöneticisi açamaz ve kendi rolünü değiştiremez. Yönetici rolü yalnız mevcut bir BT yöneticisinden gelir. İlk hesap sunucudaki komutla açılır.

Boş sektör veya boş firma hiçbir kayıt görmez. Tüm kiracılar için her iki kapsamda da açık değer `tum` olmalıdır. Yerel hesaplar boş kapsamla açılır.

## Ağı ve güvenlik duvarını geri alma

Önce yalnız güvenlik duvarı kuralı silinir. Başka kurala dokunulmaz. Sonra süreç durdurulup manifesto ağ alanı olmadan yeniden başlatılır. Dinleme yine `127.0.0.1` olur.

```text
deploy\windows\AgaAc-MDORM.ps1 -Kapat -InstallRoot <kurulum> -DinlemeAdresi <sunucu LAN IP> -IzinliAg <CIDR listesi> -Program <runtime>\.venv\Scripts\python.exe
deploy\windows\Durdur-MDORM.ps1 -RuntimeRoot <kurulum>
deploy\windows\Baslat-MDORM.ps1 -RuntimeRoot <kurulum> -PgRoot <pg> -Port 8741 -Database mdorm_dev
```

Yerinde yükseltmenin geri alınması bundan ayrıdır ve yukarıdaki `GeriAl-Yerinde.ps1` komutudur. Sıra: önce ağı kapat, sonra gerekirse yerinde geri al.
