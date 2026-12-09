# 0.1.23 Windows prova planı

0.1.22 incelemesi iki kökte 139 testi geçirdi. PID yeniden kullanımı düşük notu kodda kapandı. WIN022 orta açık kaldı. Bu oturum Windows PowerShell ve CIM çalıştırmadı. Linux `/proc` okuması Windows CIM kanıtı değildir. Aşağıdaki adımlar geçti sayılamaz. Canlı yükseltme onaylı değildir.

## Salt okunur CreationDate duman testi

Henüz API açmadan, bir kez:

`System.Management.ManagementObjectSearcher` ile `SELECT ProcessId, CreationDate FROM Win32_Process WHERE ProcessId = <kendi pid>` çalıştırılır. Yalnız `PropertyData.Value` türünün adı ve değerin `^\d{14}\.\d{6}[+-]\d{3}$` ile uyup uymadığı yazılır. Komut satırı, ortam ve sır yazılmaz. Süreç durdurulmaz.

Dizgi ve biçim tutuyorsa kimlik sorgusu bu ham değeri kullanır. Değer `DateTime` ise betik onu DMTF yapmaz; komut satırı okunmaz ve durdurma fail-closed kalır. `ToDmtfDateTime` bu uyumu sağlamak için eklenmez.

## Durum

API, yaşam döngüsü, ikinci FILETIME, yol negatifleri ve geri alma hâlâ koşulmadı. Yeni hedef süreci yok. 0.1.20/0.1.21 prova sonunda PgRoot 90 dosya hash'i, sır baytları ve canlı kayıt hash'i aynıydı. 0.1.3 HTTP 200, port 8000, 8741 ve PostgreSQL 55432 korunmuştu. Bu oturum hedefe yazmadı.

## Koşulacaklar

1. Yeni SHA-256 doğrulanır. Kod yalnız runtime köküne konur. Dolu köke `Kur-MDORM.ps1 -Apply` yok.
2. CreationDate duman testi yukarıdaki gibi salt okunur koşulur.
3. Runtime `.venv` ile seçilen boş portta API açılır. Taban Python çocuğu durdurma kümesine girer. API-only kapanışta ikinci FILETIME uyuşmazsa kimse durmaz. 8741, 55432, 8000, 8800 ve `-LegacyTransition` yoktur.
4. Yol negatifleri ve runtime geri alma ayrı koşulur.
