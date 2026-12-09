# MDORM 0.1.99.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.98 durur. Head `0031_yazma_kilit` durur. Kaynak katalog sayıları değişmez.

- Öznitelik değeri yazması `require_write_pair` kullanır. Değer çiftlere ayrılmaz. Kayıttaki her çift yazanın çiftlerinden biriyle eşleşmezse `403` ve `KAPSAM` döner. `(04,701)+(01,702)` partisine `(04,702)` kullanıcısı yazamaz.
- `GET /v1/oznitelikler?alan_ad`, `POST /v1/oznitelikler/{id}/yayin` kimliği ve değer gövdesindeki `oznitelik_id` boş karakterde `422` döner.
- `ad` sayıya çevrilmez. Yalnız metin kabul edilir.
- Yasak ad kontrolü NFKC, Türkçe katlama ve ı/ş/ğ/ç/ö/ü sadeleştirmesinden sonra kelime bazındadır. `Eşik`, `EŞİK`, `Ödeme matrisi`, `ＰＲＭ`, `Grup VKN` ve `limit_esik` reddedilir.
- `0031` tetiği, yayın satırının doğrudan eklenmesini ve talep edenden yayınlanmasını durdurur. Geçiş `ONAYLANDI` görev ister.
- Aynı alandaki ad, sadeleştirilmiş biçimde tek açıktır. Büyük ve küçük harf çakışması `409` döner.
- Genel karar ucu da yazma hız sınırına girer. OpenAPI okuma parametrelerini yazar. `party ` kırpması yazma ve okumada aynıdır.
- `0031` geri alınca tekillik ve dört göz tetiği kalkar. `0030` geri alınca satır sonu ve `REDDEDILDI` durumu eski haline döner.
