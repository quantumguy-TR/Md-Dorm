# MDORM 0.1.101.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı ve Nexus yazımı yoktur. 0.1.100 durur. Head `0033_altin_aday` durur. Kaynak katalog sayıları değişmez.

- `POST /api/v1/taraf/altin-aday` CLM adayını kuyruğa alır. Altın kayıt otomatik açılmaz. Boş kapsam `403`. Tekrar anahtarı sözleşme ve organizasyondur.
- Veri sorumlusu yeni kayıt, bağ veya red önerir. İkinci kişi onaylar. Öneren onaylayamaz. Karar satırını uygulama rolü güncelleyemez. Eşzamanlı onay `409` döner.
- Aynı VKN birden fazla sözleşmede tek kayda bağlanır. Unvan yalnız skor gösterir. Eşik boş kalır.
- Kimlik yanıtta maskelidir. Gerçek kişiyi KVKK rolü görür. Kişi adı denetime yazılmaz. Beş haneli TCKN `eksik_kimlik` olarak kuyrukta kalır.
- İçe aktarma `gelen\<ad>.csv.dpapi` dosyasındadır. Özet, DPAPI CurrentUser çözme, satır sayısı ve şema sırayla bakar. Biri tutmazsa satır yazılmaz. Düz CSV diske yazılmaz. Betik yalnız `mdorm.operator` oturumunda çözülür.
