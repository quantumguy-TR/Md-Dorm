# 0.1.22 Windows prova planı

0.1.21 incelemesi 138 testi geçirdi ve WIN020 kapandı. Açık orta veya yüksek bulgu yoktu. Düşük not, komut sorgusunun yalnız PID süzmesiydi. Bu oturum Windows PowerShell ve CIM çalıştırmadı. Linux `/proc` denemesi Windows CIM kanıtı değildir. Aşağıdaki adımlar geçti sayılamaz. Canlı yükseltme onaylı değildir.

## Doğrulanacak WQL uyarısı

Komut sorgusu `ExecutablePath` ve `CreationDate` değerlerini envanterdeki ham sağlayıcı değerleriyle bağlar. Yol içindeki ters bölü `\\`, tek tırnak `\'` olur. `CreationDate` biçimi `yyyyMMddHHmmss.ffffff±UUU` olmalıdır. Bunu `DateTime` veya `ToDmtfDateTime` ile yeniden üretmek mikrosaniye veya saat dilimi farkı yaratabilir. Gerçek Windows CIM'de aynı süreç için sorgunun bir satır döndürdüğü, PID yenilenince satır dönmediği ayrıca doğrulanmalıdır. Uyuşmazlıkta yalnız PID sorgusuna düşülmez; komut satırı okunmaz.

## Durum

API, yaşam döngüsü, negatif, yol ve geri alma hâlâ koşulmadı. Yeni hedef süreci yok. 0.1.21 prova sonunda PgRoot 90 dosya hash'i, sır baytları ve canlı kayıt hash'i aynıydı. 0.1.3 HTTP 200, port 8000, 8741 ve PostgreSQL 55432 korunmuştu. Bu oturum hedefe yazmadı.

## Koşulacaklar

1. Yeni SHA-256 doğrulanır. Kod yalnız runtime köküne konur. Dolu köke `Kur-MDORM.ps1 -Apply` yok.
2. Gerçek CIM'de envanter sorgusu `CommandLine` seçmez. Aday komut sorgusu pid, ppid, yol ve DMTF oluşturma zamanını birlikte ister.
3. Aynı PID farklı oluşturma zamanı, yol veya ebeveyn ile komut satırı okunmaz.
4. Runtime API ve API-only durdurma seçilen boş portta koşulur. 8741, 55432, 8000, 8800 ve `-LegacyTransition` yoktur. İkinci FILETIME uyuşmazsa kimse durmaz.
5. Yol negatifleri ve runtime geri alma ayrı koşulur.
