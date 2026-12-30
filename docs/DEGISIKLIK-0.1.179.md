# MDORM 0.1.179.dev0 değişiklikleri (30.12.2026)

Kullanıcı isteği: "Bunları kullanarak içerideki müşteri kartlarının doğrulanmış ve eksiksiz olanlarını altın kayıt için işaretleyelim."

## Altın kayıt (veri) işareti

**Göç 0085_altin_isaret:** `party_altin_isaret` tablosu eklendi. Satırlar yalnız eklenir, kartın güncel durumu son satırıdır. Durumlar:

| Durum | Anlamı |
|---|---|
| ADAY | Kural kartı uygun buldu, onay bekliyor |
| ONAYLANDI | Ana Veri Birimi onayladı, kart altın kayıt |
| REDDEDILDI | Ana Veri Birimi reddetti |
| DUSTU | Kartın verisi bozuldu, işaret kalktı |

Kartlar iki sınıfa ayrılır:

| Sınıf | Anlamı |
|---|---|
| TAM | Tüm kontroller geçti |
| UNVAN_FARKI | Yalnız unvan yazımı fraud.com'dakinden farklı, teyit gerekir |

**Kural ALTIN-KAYIT-1 (`mdorm altin-isaret oner [--kuru]`):** Kapsamı Logo'da 120 (alıcılar) hesap kodlu kartla gelen tüzel müşterilerdir. Kontroller:

- Kart aktif.
- Tek ve geçerli vergi numarası (VKN) var.
- fraud.com KYB Radar'da VKN ile eşleşti.
- Sicil durumu aktif.
- Süren risk bayrağı yok.
- fraud.com risk bandı düşük ya da göstergesiz.
- MD-DORM risk önerisi Düşük.
- Geçerli Orta ya da Yüksek risk kararı yok.
- MERSİS numarası, il, adres, vergi dairesi ve Logo firma bağı var.
- Açık aktarım sorunu yok.
- Unvan fraud.com'dakiyle aynı. Bu kontrol tutmayıp diğerlerinin hepsi geçerse kart UNVAN_FARKI sınıfına girer.

Kural yalnız öneri yazar. Yeni uygun kart ADAY olur. Verisi bozulan ADAY ya da ONAYLANDI kart DUSTU olur. Reddedilmiş kart aynı sınıfla yeniden önerilmez.

**Onay ekranı /altin-isaret:** Yalnız tüm kapsamlı Ana Veri Birimi açabilir. Ekranda özet tablo, süzgeçler ve iki unvan yan yana görünür.

- Seçilen kartlar ya da süzgeçteki aday kartların tamamı (en çok 5.000) gerekçeyle onaylanır veya reddedilir.
- Onay anında kontroller yeniden yapılır. Verisi bozulan kart onaylanmaz.
- Öneren yerel komut, onaylayan insandır (dört göz).

**İş ortağı sayfası:** Kartın altın kayıt işareti ayrı bir kutuda görünür.

## Değişmeyenler

- `altin_yasam` (sözleşme/CLM yaşamı ve finans kapısı) değişmez. Oradaki "aktif" durumu yalnız CLM onayıyla verilir.
- Kart verisi değişmez. MERSİS numarası karta kimlik olarak eklenmez.
