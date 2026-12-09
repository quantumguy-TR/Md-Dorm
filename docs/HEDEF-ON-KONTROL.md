# Hedef gözlem kaydı

Bu dosya kurulum öncesi nottur. MDORM bu makineye kurulmamıştır. Bu oturum hedefe bağlanmadı; aşağıdaki satırlar kullanıcı tarafından doğrulanmış kayıttır, uzaktan tarama sonucu değildir.

| Alan | Değer |
| --- | --- |
| Kayıt adı | MDORM-SUNUCU |
| Adres | 192.0.2.1 |
| Sistem | Windows Server 2022 Datacenter, 64 bit, 10.0.20348 |
| CPU | 4 mantıksal |
| Bellek | 16 GiB, gözlem anında yaklaşık 10,5 GiB boş |
| Disk C: | 199 GiB, gözlem anında yaklaşık 160 GiB boş |
| TCP 8000 | Dolu. PID 3884. Süreç adı `python`. Durdurulmaz, portu alınmaz, o kurulum güncellenmez. |
| TCP 80 ve 443 | Gözlem anında dinleyici görülmedi. Kurulumda yeniden ölçülür. MDORM bu portları seçmez. |
| Python | `py` 3.12.10, pip 25.0.1, aynı kuruluma çözülür. |
| PATH | `python3`, `node`, `npm`, `java`, `psql`, `docker` görünmedi. Yokluk kanıtı değildir. |
| Hizmetler | PostgreSQL veya RabbitMQ adında hizmet bulunamadı. Başka adla kurulu olabilirler. |
| Dizinler | `C:\TEMP`, `C:\MDORM`, `C:\MDORM-DEV`, `C:\MDORMSecure` yoktu. Betik `C:\TEMP` oluşturmaz. |
| MDORM portu | Henüz seçilmedi. Kurulum betiği dolu portu boş saymaz. |
| Yazılım | Kullanıcı, sunucuda yalnız dev/test uygulamaları olduğunu bildirdi. |
| Erişim | Sonraki dağıtım için salt okunur erişim vardır. Bu oturum uzak komut çalıştırmadı. Yazma yapılmadı. |

Kurulum ancak insan, paketi `C:\TEMP` altına kopyaladıktan ve boş bir port ölçtükten sonra kendi makinesinde çalıştırır. Betik güvenlik duvarını, PATH’i, PID 3884’ü ve diğer programları değiştirmez.
