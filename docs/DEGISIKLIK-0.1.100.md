# MDORM 0.1.100.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.99 durur. Head `0032_surum_tekillik` durur. Kaynak katalog sayıları değişmez.

- Yayın tekilliği sürümle uyumludur. Açık talep ve aynı sürüm numarası tektir. Yayındaki adın yeni sürümü onaylanır; eski sürüm yayında kalır. `Kalem` ile `KALEM` aynı addır. `ADI` ile `Adi` Türkçe `I`/`i` ayrımı yüzünden aynı değildir.
- Karar ucundaki benzersizlik ihlali `409` ve `TEKILLIK` döner.
- Aynı adın birden fazla yayın satırı varsa `0031`/`0032` açık mesajla durur. Prova dosyası yazılmaz.
- Görünmeyen kayda yazma `404` döner. Görünen ama yazılamayan çapraz çift `403` döner.
- Yasak ad araması NFKC, sıfır genişlik ve biçim karakteri silme, Kiril ve Yunan benzeri harf eşlemesi, birleşik iskelet ve kelime kökü kullanır. `P.R.M 01`, `V.K.N.`, `T.C.K.N`, `p-r-m`, `PRM01`, `VKNNo`, `Esikdeger`, `Eşikler`, `Kredi eşiği`, `Onay pozisyonu`, `Ödemeler` ve Kiril `РRM` reddedilir. `Teminat Mektupları`, `Canlı Maliyet`, `Kalite` gibi adlar kalır.
- Yayın kararı yalnız eklenebilir `oznitelik_karar_kaydi` satırından doğrulanır. Uygulama rolü bu satırı güncelleyemez. `belge` kaynağı yalnız göç sahibi rolüne açıktır. `ad_norm` üretilmiş sütundur.
