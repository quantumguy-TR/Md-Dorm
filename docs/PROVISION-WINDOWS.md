# Windows bağımlılık planı

Bu plan kurulumu yapmaz. MDORM-SUNUCU üzerinde yazma yapılmamıştır. PostgreSQL sessizce SQLite ile değiştirilmez. Kabul iddiası yoktur.

Gözlem, salt okunur kayıttır ve yokluk kanıtı değildir:

- `py` Python 3.12.10 ve pip 25.0.1 ile aynı kuruluma çözülür.
- `python3`, `node`, `npm`, `java`, `psql`, `docker` PATH’te görünmedi. Bu, diskte olmadıkları anlamına gelmez.
- Adında PostgreSQL veya RabbitMQ geçen hizmet bulunamadı. Başka adla kurulu olabilirler.
- `C:\TEMP`, `C:\MDORM`, `C:\MDORM-DEV` ve `C:\MDORMSecure` yoktu.
- TCP 8000, PID 3884, süreç adı `python`. Durdurulmaz.

## 1. Python — proje sanal ortamı

Genel Python ve PATH değiştirilmez. Port 8000’i dinleyen süreç kullanılmaz ve güncellenmez.

Kurulum betiği yalnız şunu yapar, ve ancak `-Apply` ile:

```text
py -3.12 -m venv C:\MDORM-DEV\.venv
C:\MDORM-DEV\.venv\Scripts\python.exe -m pip install --require-virtualenv -r requirements.lock
```

Sürüm 3.12 değilse betik durur. `python3` çağrılmaz. Sistem pip’i çalıştırılmaz.

## 2. PostgreSQL — ayrı onay

Uygulama PostgreSQL 16 ve ICU `tr-TR` ister. Betik veritabanını kendiliğinden kurmaz.

| Seçenek | Etki | Bu pakette |
| --- | --- | --- |
| A. Proje dizini | Zip ile gelen veya ayrıca verilen ikililer `C:\MDORM-DEV\pgsql` ve veri `C:\MDORM-DEV\pgdata` altına alınır. Dinleme 127.0.0.1 ve kurulumda ölçülen boş bir port. Windows hizmeti yok. | İkili bu arşivde yoktur. `-Onay` olmadan hiçbir kopya yapılmaz. Betik henüz ikili kurmaz. |
| B. Makine hizmeti | PostgreSQL Windows hizmeti, paylaşılan port ve olası güvenlik duvarı. | Betik bunu reddeder. Yazılı onaydan sonra ayrı iş olarak ele alınır. |

Her iki seçenek de disk ve port kullanır. Onay olmadan ikisi de başlamaz. Port 8000, 8800, 80 ve 443 aday değildir. 5432 ancak kurulum anında boş ölçülürse aday olur; boş varsayılmaz.

Roller yine `mdorm_owner` ve `mdorm_app` olur. Başka veritabanına yetki verilmez.

## 3. RabbitMQ, Java, Docker

KEO canlı yolu kapalıdır. Camel ve RabbitMQ bu kuruluma girmez. Java veya Docker kurulumu host genelinde etki eder ve ayrı onay ister. PATH’te olmamaları, ileride kurulmayacakları anlamına gelmez; bu paket onları kurmaz.

## 4. Dizinler

`C:\TEMP` yoktu. Betik bu klasörü oluşturmaz. Operatör klasörü açmayı seçer, paketi içine kopyalar, sonra ön kontrolü çalıştırır.

`C:\MDORM-DEV` kurulum anında yeniden kontrol edilir. Varsa üzerine yazılmaz. `C:\MDORMSecure` sır kasasıdır; bu paket oluşturmaz.
