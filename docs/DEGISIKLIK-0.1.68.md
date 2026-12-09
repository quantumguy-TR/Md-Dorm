# MDORM 0.1.68.dev0 değişiklik notu

0.1.67 Windows provası kaldı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Write-MdrmAtomicText` artık `File.Replace` üçüncü argümanına `$null` vermez. PowerShell 5.1 bu `$null` değerini boş yola çevirir; .NET Framework «The path is not of a legal form» der ya da kilitli hedefte dakikalarca bekler. Yazım süreli deneme, gerçek yedek yolu, kopya yedeği ve `YAZMA_SURE` / `YAZMA_KILIT` kodu kullanır. Kaplama manifesto ile araç özetini birlikte yazar; biri düşerse kod kopyası geri alınır. Yarım kaplamada araç özeti testleri açık nedenle atlanır. `Add-Member` boruya sızmaz. Anahtar okuma örtük yol kullanmaz. Güvenlik duvarı kanıtı BOM'suz yazılır. Geri alma zaman aşımı varsayılanı 600 saniyedir.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 277 geçti, 0 kaldı, 4 atlandı, 281 toplandı. Atlananlar RabbitMQ laboratuvarı ve PATH üzerinde `pwsh` arayan eski betik testleridir. pwsh 7.4.6 ile 5 test gerçekten koştu: bayt dönüşü, `-Dogrula` ve anahtar okuma, pg sarmalayıcısı, zaman aşımı, atomik yazım. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
