# MDORM 0.1.186 değişiklikleri (31.12.2026)

## Kart türü düzeltmesi (TÜZEL → GERÇEK)

11 Aralık Logo aktarımında 1.157 kart dökümdeki "tur = tuzel" değeriyle tüzel kişi olarak açıldı. Bu kartlarda vergi numarası (VKN) yok, yalnız geçerli bir T.C. kimlik numarası (TCKN) var ve unvanları kişi adı.

| Parça | Ne yapar |
|---|---|
| Göç 0088 `party_tur_duzeltme` | Öneri, onay ve red satırları; yalnız eklenir |
| `mdorm tur-duzelt oner [--kuru]` | Kural TUR-DUZELT-1: adayları ADAY yazar, kartı değiştirmez |
| `/tur-duzelt` ekranı | Tüm kapsamlı Ana Veri Birimi seçilenleri ya da süzgeçteki tümünü gerekçeyle onaylar/reddeder; öneren onaylayamaz |
| Onay | `party_type = GERCEK`, `data_class = KISISEL`, sürüm +1, entity_version (fark ve gerekçe), `party.updated` olayı, audit |
| Aktarım | Yalnız TCKN taşıyan "tuzel" satırdan açılan yeni kart artık GERÇEK açılır; kaynak satırın türü ve fark anahtarı değişmez |

Aday koşulu: AKTİF, TÜZEL, etkin VKN ve MERSİS numarası yok, etkin ve geçerli TCKN var, sicil satırı yok, sözleşmede taraf değil. Unvanda şirket türü eki ya da rakam varsa kart elle incelenmek üzere dışarıda kalır. Unvanında ticari iş sözcüğü (ticaret, petrol, nakliyat vb.) geçen kart "şahıs işletmesi" diye işaretlenir; o da gerçek kişidir.

Onaydan sonra bu kartların adı ve kimlik numarası, kişisel veri yetkisi (KVKK sorumlusu) olmayan kullanıcılara gizli gösterilir.
