# MDORM 0.1.51.dev0 değişiklik notu

0.1.50 incelemesinin son orta artıklarını kapatır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. `DELETE` yoktur.

## Referans

`bank_id` onaylı `bank_master` ister. Fiyat ağacının `parent_id` değeri onaylı fiyat düğümü ister. Taslak bankaya kanal ve taslak ebeveyne fiyat düğümü `422` ve `KAYIT_YOK` döner. Boş ebeveyn, kök düğüm için serbesttir. Raporlama hiyerarşisinin `parent_id` alanı bu kurala girmez.

## Onay

`approve_master` onay anında bağlı referansları yeniden okur. Referans yoksa veya onaylı değilse onay `422` ve `REFERANS_ONAYSIZ` olur. Ürün ağacı satırı ve rota adımı taslak başlığa yazılabilir. Satır, başlık `ONAYLI` olmadan onaylanamaz.

## Windows

Açık `-WorkspaceRoot` olarak `C:\TEMP` ve altı reddedilir. Kod `TEMP_YASAK` olur. İzinli çalışma alanı yalnız kullanıcı profilinin kendisi veya altıdır. Profil `USERPROFILE` ile okunur; Windows yolu yoksa `C:\Operator` kullanılır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 212 geçti, 0 kaldı, 4 atlandı. Toplam 216. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok.
