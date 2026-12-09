# MDORM 0.1.70.dev0 değişiklik notu

0.1.69 bağımsız incelemesi kaldı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Invoke-MdrmNative` çıplak adı `Test-Path -LiteralPath` ile çalışma dizininde aramaz. Yol ayırıcısı yoksa Windows'ta önce `$env:SystemRoot\System32` tam yolu, sonra `Get-Command -CommandType Application` kullanılır. Çalışma dizini aday değildir. Yol içeren ad bulunamazsa PATH aranmaz. `psql`, `pg_dump`, `pg_restore`, `pg_ctl` ve `initdb` paket içi tam yoldur; çıplak ad reddedilir. Aynı kural `py` çözümüne, `cmd.exe` yoluna ve Windows `icacls` / `whoami` / `powershell.exe` çağrılarına uygulanır. Böylece port tarama, ACL, yükseltme ve ilk yönetici, araç çalışma dizininde yok diye kilitlenmez ve oradaki sahte dosyayı seçmez.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 284 geçti, 0 kaldı, 4 atlandı, 288 toplandı. Atlananlar RabbitMQ laboratuvarı ve PATH üzerinde `pwsh` arayan eski betik testleridir. pwsh 7.4.6 ile 7 test gerçekten koştu: çıplak ad, tam yol, bulunamayan komut, PATH'siz koşu, System32 tercihi, NOTICE stderr ve 0.1.67 sarmalayıcıları. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
