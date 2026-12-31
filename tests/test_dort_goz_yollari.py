"""Yazma uçları dört gözden geçer ya da gerekçeli izin listesindedir.

party.py içindeki party_role INSERT yalnız _replace_children fonksiyonundadır.
O satır, dört gözden geçmiş taraf talebinin çocuk kaydıdır. Tek istisna kisi_kurum.bireysel_musteri:
yalnız BIREYSEL_MUSTERI rolünü ekler (silmez, kimlik ve unvanı değiştirmez), denetim izine yazılır (0.1.169).
"""

import ast
import inspect
import re
from pathlib import Path

MARKERS = frozenset({
    "create_master",
    "approve_master",
    "create_contract_card",
    "approve_contract_card",
    "request_life_transition",
    "approve_life_transition",
})

SQL_OWNERS = {
    "location": set(),
    "contract_card": {"create_contract_card"},
    "party_role": {"_replace_children", "bireysel_musteri"},
    "life_state": {"approve_life_transition"},
}

SQL_PATTERNS = {
    "location": re.compile(r"INSERT\s+INTO\s+location\b", re.I),
    "contract_card": re.compile(r"INSERT\s+INTO\s+contract_card\b", re.I),
    "party_role": re.compile(r"INSERT\s+INTO\s+party_role\b", re.I),
    "life_state": re.compile(r"UPDATE\s+product_lifecycle\s+SET\s+life_state\b", re.I),
}


WRITE_ALLOWLIST = {
    ("POST", "/v1/kisi-bag/oner"): "Sicil satırından kişi-kurum bağ ÖNERİSİ ekler; ana kartı değiştirmez, bağ onayı ayrı karardır.",
    ("POST", "/v1/kisi-bag/{bag_id}/karar"): "Öneri bağını onaylar ya da reddeder; ana kartı değiştirmez, olay satırı eklenir ve denetim izine yazılır.",
    ("POST", "/v1/kisi-bag/capraz-dogrula"): "İbraz edilen kimliği sicil deseniyle karşılaştırıp sonuç satırı ekler; TCKN saklanmaz, ana kart değişmez.",
    ("POST", "/v1/kisi-bag/yetki-denetle"): "Süresi dolan bağlara PASIF olayı ekler; ana kartı değiştirmez, denetim izine yazılır.",
    ("POST", "/v1/parties/{party_id}/bireysel-musteri"): "Gerçek kişi kartına bireysel müşteri rolü ekler; kimlik ve unvan değişmez, denetim izine yazılır.",
    ("POST", "/v1/parties/{party_id}/kimlik-dogrulama"): "Bireysel kimlik doğrulama sonucunu ekler; ana kartı değiştirmez, satır değiştirilemez ve denetim izine yazılır.",
    ("POST", "/risk/{party_id}/karar"): "Risk kararı ana kartı değiştirmez; yalnız eklenen, gerekçeli ve denetim izine yazılan birim kararıdır.",
    ("POST", "/v1/bos-kapsam/{tur}/{row_id}"): "Boş kapsamlı lokasyon veya org birimine sektör ve firma talebi açar. Onay ayrı karar ucundadır.",
    ("POST", "/v1/change-requests"): "Taraf değişim talebi açar. Onay ayrı karar ucundadır; kart bu uçta onaylı yazılmaz.",
    ("POST", "/v1/rule-requests"): "Nexus kural önerisini onay kuyruğuna bırakır. Yayın bu uçta yoktur; ana kart yazılmaz.",
    ("POST", "/v1/change-requests/{request_id}/submit"): "Talebi onay kuyruğuna bırakır. Yazan, kararı bu uçta veremez.",
    ("POST", "/v1/approvals/{task_id}/decision"): "Onay kuyruğunun kararı. Açan ile onaylayan ayrımı karar fonksiyonundadır.",
    ("POST", "/v1/parties/{party_id}/deactivate"): "Onaylı tarafı pasife alır. Yeni ana kart taslağı açmaz.",
    ("POST", "/v1/controls/payment-window"): "Ödeme penceresi kontrolüdür. Kalıcı ana kart yazmaz.",
    ("POST", "/v1/controls/migrated-bank"): "Göçmüş banka kontrolüdür. Kalıcı ana kart yazmaz.",
    ("POST", "/v1/validate"): "Alan doğrulamasıdır. Kayıt açmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/rules"): "Kural taslağı açar. Yayın ayrı uçtadır; ana veri kartı değildir.",
    ("POST", "/v1/rules/{rule_id}/tests"): "Kural testi kaydeder. Ana veri kartı değildir.",
    ("POST", "/v1/rules/{rule_id}/simulate"): "Kural simülasyonudur. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/rules/{rule_id}/submit"): "Kuralı gözden geçirmeye bırakır. Yazan kendi kuralını bu uçta yayınlamaz.",
    ("POST", "/v1/rules/{rule_id}/publish"): "Kural yayını ayrı gözden geçirme rolündedir. Ana veri kartı değildir.",
    ("POST", "/v1/rules/{rule_id}/versions"): "Kural sürümü ekler. Ana veri kartı değildir.",
    ("POST", "/v1/rules/{rule_id}/rollback"): "Kural sürümünü geri alır. Ana veri kartı değildir.",
    ("POST", "/v1/rules/{rule_id}/retire"): "Kuralı emekliye ayırır. Ana veri kartı değildir.",
    ("POST", "/v1/decide"): "Karar motoru çalışır. Yeni ana kart taslağı açmaz.",
    ("POST", "/v1/decide:batch"): "Toplu karar çalışır. Yeni ana kart taslağı açmaz.",
    ("POST", "/v1/catalog-values"): "Boş katalog listesine değer ekler. Sözleşme veya lokasyon kartı açmaz.",
    ("POST", "/v1/contracts/{contract_id}/gates/{gate}"): "Kapı onayı ayrı roldedir. Taslak kart, dört gözden geçmeden kapıya girmez.",
    ("POST", "/v1/contracts/{contract_id}/clauses"): "Hüküm metni kapı onayını düşürür. Kartı taslaktan kapıya atlamaz.",
    ("POST", "/v1/categories"): "Kategori ağacı. Ana sözleşme veya lokasyon taslağı değildir.",
    ("POST", "/v1/org-units/{org_id}/logo-map"): "Logo organizasyon eşlemesi. Ana kart taslağı değildir.",
    ("POST", "/v1/merges"): "Birleştirme talebi açar. Onay ayrı karar ucundadır.",
    ("POST", "/v1/merges/{merge_id}/unmerge"): "Birleştirmeyi ayırır. Ayıran, birleştiren kişiden farklı roldedir.",
    ("POST", "/v1/rules/dmn"): "DMN XML yükler. Ana kart yazmaz; geçersiz XML reddedilir.",
    ("POST", "/v1/quality/score"): "Kalite skoru hesaplar. Ana kart taslağı açmaz.",
    ("POST", "/v1/matches/decide"): "Eşleşme kararı. Ana kart taslağı açmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/products/{product_id}/categories"): "Ürüne kategori bağlar. Sözleşme veya lokasyon taslağı değildir.",
    ("POST", "/v1/products/{product_id}/hazards"): "Ürün tehlike işareti. Ana sözleşme taslağı değildir.",
    ("POST", "/v1/org-units/succession"): "Organizasyon halefiyeti. Onay kuyruğundan ayrı bir tarih kaydıdır.",
    ("POST", "/v1/field-cards"): "Alan kartı. Ana sözleşme veya lokasyon taslağı değildir.",
    ("POST", "/v1/retention-rules"): "Saklama kuralı taslağı. Onay ayrı uçtadır.",
    ("POST", "/v1/retention-rules/{data_class}/approve"): "Saklama kuralı onayı. Yazan ile onaylayan ayrımı bu uçtadır.",
    ("POST", "/v1/legal-holds"): "Hukuki tutma kaydı. Ana kart taslağı değildir.",
    ("POST", "/v1/parties/{party_id}/destroy"): "İmha isteği. Sertifika üretir; ana kartı onaysız açmaz.",
    ("POST", "/v1/quality/scores"): "Kalite skoru kaydı. Ana kart taslağı değildir.",
    ("POST", "/v1/quality/issues/{issue_id}/status"): "Kalite sorunu durumu. Ana kart taslağı değildir.",
    ("POST", "/v1/external/fixtures"): "Dış doğrulama fikstürü. Canlı kamu çağrısı yoktur.",
    ("POST", "/v1/external/verify"): "Fikstür doğrulaması. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/approval-chains"): "Onay zinciri tanımı. Ana kart taslağı değildir.",
    ("POST", "/v1/approval-chains/{table_id}/publish"): "Onay zincirini yayınlar. Ana kart taslağı değildir.",
    ("POST", "/v1/approval-chains/{code}/evaluate"): "Onay zincirini değerlendirir. Kayıt açmaz.",
    ("POST", "/v1/gtin/validate"): "GTIN kontrolü. Kayıt açmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/gtin/prefixes"): "GTIN ön eki. Ana kart taslağı değildir. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/products/{product_id}/gtin"): "Ürüne GTIN bağlar. Sözleşme veya lokasyon taslağı değildir.",
    ("POST", "/v1/dsar"): "İlgili kişi başvurusu açar. Ana kart taslağı değildir.",
    ("POST", "/v1/dsar/{request_id}/proof"): "Başvuruya kanıt ekler. Ana kart taslağı değildir.",
    ("POST", "/v1/dsar/{request_id}/review"): "Başvuru incelemesi. Ana kart taslağı değildir.",
    ("POST", "/v1/dsar/{request_id}/action"): "Başvuru sonucu. Ana kartı onaysız onaylamaz.",
    ("POST", "/v1/rules/dmn/evaluate"): "DMN değerlendirmesi. Kayıt açmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/siem/deliver"): "Denetim teslim denemesidir. Ana kart yazmaz.",
    ("POST", "/v1/logo/mappings"): "Logo alan eşlemesi. Ana kart taslağı değildir.",
    ("POST", "/v1/logo/fixtures"): "Logo okuma fikstürü. Canlı Logo yazımı kapalıdır.",
    ("POST", "/v1/logo/read-sql"): "Salt okunur Logo SQL planı. Yazma yoktur.",
    ("POST", "/v1/example-parameters"): "Örnek parametre taslağı. Onay ayrı uçtadır.",
    ("POST", "/v1/example-parameters/{code}/approve"): "Örnek parametre onayı. Yazan kendi kaydını bu akışta onaylamaz.",
    ("POST", "/v1/outbox/consume-sim"): "Simülasyon tüketicisi. Ana kart taslağı açmaz.",
    ("POST", "/v1/taslak/sozlesme-entegrasyon/dogrula/sirket"): "CLM taslak doğrulaması. Karar vermez ve ana karta yazmaz.",
    ("POST", "/v1/taslak/sozlesme-entegrasyon/dogrula/kisi"): "CLM taslak kişi doğrulaması. Karar vermez ve ana karta yazmaz.",
    ("POST", "/v1/taslak/sozlesme-entegrasyon/temsil"): "CLM taslak temsil kaydı. Karar vermez. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/taslak/sozlesme-entegrasyon/malzeme"): "CLM taslak malzeme kaydı. Karar vermez. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/taslak/sozlesme-entegrasyon/olay"): "CLM taslak olayı. Karar vermez. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/taslak/sozlesme-entegrasyon/nexus/oneri"): "Nexus taslak önerisi. Karar vermez. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/taslak/sozlesme-entegrasyon/clm/olay"): "CLM taslak olayı. Karar vermez. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/sozlesmeler/{contract_id}/belgeler"): "PDF saklar. Sözleşme kartının dört gözü ayrı uçtadır.",
    ("POST", "/v1/sozlesmeler/belgeler/{document_id}/ayristir"): "Belge ayrıştırması. Kart durumunu taslaktan kapıya atlamaz.",
    ("POST", "/v1/sozlesmeler/oneriler/{proposal_id}"): "Alan önerisi kararı. Kartın dört göz onayı değildir.",
    ("POST", "/v1/sozlesmeler/maddeler/{extract_id}/kabul"): "Ayrışan madde kabulü. Kartın dört göz onayı değildir.",
    ("POST", "/giris"): "Oturum açar. Ana veri yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/cikis"): "Oturumu kapatır. Ana veri yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/giris"): "Yerel parola girişi. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/cikis"): "Yerel oturumu kapatır. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/hesap/sifre"): "Parola değiştirir. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/kullanicilar"): "BT yöneticisi kullanıcı ekler. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/kullanicilar/{user_id}/rol"): "BT yöneticisi rol verir. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/kullanicilar/{user_id}/durum"): "BT yöneticisi hesabı kapatır. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/kullanicilar/{user_id}/sifre-sifirla"): "BT yöneticisi parola sıfırlar. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/kullanicilar/zarf/{zarf_id}/al"): "Parola zarfını teslim alan bir kez okur. Açan kişi göremez. Ana kart yazmaz.",
    ("POST", "/v1/kullanicilar/{user_id}/kapsam"): "BT yöneticisi kapsam verir. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/kullanicilar/{user_id}/kapsam/{scope_id}/kapat"): "BT yöneticisi kapsamı pasifleştirir. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/giris/parola"): "HTML yerel giriş. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/hesap/sifre"): "HTML parola değiştirme. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/kullanicilar/ekle"): "HTML kullanıcı ekleme. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/kullanicilar/rol"): "HTML rol verme. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/kullanicilar/kapat"): "HTML hesap kapatma. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/kullanicilar/sifirla"): "HTML parola sıfırlama. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/kisi-bag/oner"): "Sicilden kişi-kurum bağ ÖNERİSİ ekler; ana kartı değiştirmez. Onay ayrı karardır.",
    ("POST", "/kisi-bag/karar"): "Dört göz kendi içindedir: öneriyi üreten onaylayamaz (DORT_GOZ); olay satırı eklenir. tests/test_kisi_kurum.py sınar.",
    ("POST", "/grup-sirket/onay"): "Dört göz veritabanı işlevinde (mdorm_grup_onay): öneren kendi önerisini onaylayamaz; yalnız Veri Yönetimi. tests/test_grup_listesi.py sınar.",
    ("POST", "/aktarim/kodlar/duzelt"): "Kod listesi ara tablo satırını düzeltir. Asıl tabloya yazmaz; terfi bu sürümde yoktur.",
    ("POST", "/aktarim/duzelt"): "Ara tablo satırını düzeltir. Ana kart yazmaz; kart terfiyle açılır.",
    ("POST", "/aktarim/terfi"): "Dört göz kendi içindedir: dosyayı yükleyen terfi ettiremez (DORT_GOZ). tests/test_aktarim.py sınar.",
    ("POST", "/aktarim/uretim/karar"): "Dört göz kendi içindedir: üretim dosyasını yükleyen kod çakışması kararı veremez (DORT_GOZ); kayıt isteyen ve onaylayan ayrı yazılır. tests/test_aktarim.py sınar.",
    ("POST", "/aktarim/uretim/recete-tamamla"): "Dört göz kendi içindedir: üretim dosyasını yükleyen reçete sürümü açamaz (DORT_GOZ); kayıt isteyen ve onaylayan ayrı yazılır. tests/test_aktarim.py sınar.",
    ("POST", "/aktarim/uretim/terfi"): "Dört göz kendi içindedir: üretim dosyasını yükleyen asıl kayda geçiremez (DORT_GOZ); kayıt isteyen ve onaylayan ayrı yazılır. tests/test_aktarim.py sınar.",
    ("POST", "/kullanicilar/kapsam"): "HTML kapsam verme. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/kullanicilar/kapsam-kapat"): "HTML kapsam kapatma. Ana kart yazmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/araclar/kimlik"): "Kimlik aracının HTML formu. Ana kart açmaz.",
    ("POST", "/partiler/yeni"): "HTML formu değişim talebine gider. Onay ayrı karar ucundadır.",
    ("POST", "/onay/{task_id}"): "HTML onay formu. Karar, talep ucundaki dört göz kuralını kullanır.",
    ("POST", "/kurallar/yeni"): "HTML kural formu. Kural yayını ayrı uçtadır.",
    ("POST", "/kurallar/{rule_id}/test"): "HTML kural testi. Ana kart açmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/kurallar/{rule_id}/simule"): "HTML kural simülasyonu. Ana kart açmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/kurallar/{rule_id}/gonder"): "HTML kural gönderimi. Yazan kendi kuralını bu formda yayınlamaz.",
    ("POST", "/kurallar/{rule_id}/yayinla"): "HTML kural yayını. Ana veri kartı değildir.",
    ("POST", "/karar"): "HTML karar formu. Yeni ana kart taslağı açmaz.",
    ("POST", "/yasam/saklama"): "HTML saklama formu. Onay ayrı uçtadır. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/yasam/dogrula"): "HTML doğrulama formu. Ana kart açmaz. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/islevler/gtin"): "HTML GTIN formu. Sözleşme veya lokasyon taslağı değildir.",
    ("POST", "/islevler/basvuru"): "HTML başvuru formu. Ana kart taslağı değildir.",
    ("POST", "/islevler/logo"): "HTML Logo formu. Canlı Logo yazımı kapalıdır.",
    ("POST", "/sozlesmeler/{contract_id}/belge"): "HTML belge yükleme. Kartın dört gözü API ucundadır.",
    ("POST", "/sozlesmeler/{contract_id}/ayristir"): "HTML ayrıştırma. Kart durumunu taslaktan kapıya atlamaz.",
    ("POST", "/sozlesmeler/oneri/{proposal_id}"): "HTML öneri kararı. Kartın dört göz onayı değildir.",
    ("POST", "/api/v1/taraf/{party_id}/dogrulama"): "CLM doğrulama kanıtı ekler. Altın kartı değiştirmez. Sapma ayrı dört göz görevi açar. Bu uç ana kartın dört göz yoluna bağlı değildir.",
    ("POST", "/v1/oznitelikler"): "Öznitelik tanımı talep açar. Yayın ayrı uçtadır. Mevcut ana veri tablosuna sütun yazmaz.",
    ("POST", "/v1/oznitelikler/{oznitelik_id}/yayin"): "Öznitelik yayını ayrı gözdedir. Talebi açan aynı kaydı yayınlayamaz.",
    ("POST", "/v1/oznitelik-degerleri"): "Yayınlanmış öznitelik değeri yan tabloya yazılır. Ana kart sütunu açmaz.",
    ("POST", "/api/v1/taraf/altin-aday"): "CLM altın adayını kuyruğa alır. Altın kayıt bu uçta açılmaz. Onay ayrı uçtadır.",
    ("POST", "/api/v1/taraf/altin-aday/{aday_id}/oneri"): "Veri sorumlusu bağlama, yeni kayıt veya red önerir. Öneren kendi adayını onaylamaz.",
    ("POST", "/api/v1/taraf/altin-aday/{aday_id}/onay"): "İkinci kişi öneriyi onaylar. Karar satırı yalnız eklenir. Öneren onaylayamaz.",
    ("POST", "/altin-isaret/karar"): "Kural (yerel komut) ADAY önerir, tüm kapsamlı Ana Veri Birimi gerekçeyle onaylar ya da reddeder. Satırlar yalnız eklenir.",
    ("POST", "/tur-duzelt/karar"): "Yerel komut ADAY yazar, tüm kapsamlı Ana Veri Birimi gerekçeyle onaylar; öneren onaylayamaz. Satırlar yalnız eklenir, tür değişimi sürüm ve entity_version ile.",
    ("POST", "/kyb-aday/karar"): "Yerel komut ADAY yükler, tüm kapsamlı Ana Veri Birimi gerekçeyle onaylar; öneren onaylayamaz. Satırlar yalnız eklenir.",
    ("POST", "/api/v1/taraf/grup-sirket"): "Grup şirket listesine VKN özeti önerilir. Düz numara saklanmaz. Yayın ayrı onay ucundadır.",
    ("POST", "/api/v1/taraf/grup-sirket/{kayit_id}/onay"): "Grup şirket kaydını önerenden ayrı Veri Yönetimi onaylar. Kart bu uçta açılmaz.",
    ("POST", "/api/v1/taraf/aday"): "Veri Yönetimi aday taraf açar. Aktiflik bu uçta yoktur. ERP kapısı ayrıdır.",
    ("POST", "/api/v1/taraf/{party_id}/yasam"): "Yaşam geçişi tabloya bakar. Aktiflik bu uçtan verilmez. CLM onayı ayrıdır.",
    ("POST", "/api/v1/taraf/{party_id}/islem-kapi"): "Teklif ve ERP kapısı karar verir. Ana kartı bu uç açmaz.",
    ("POST", "/api/v1/taraf/istisna"): "İstisna önerisi eşik verisini ister. Yayın ayrı onay ucundadır.",
    ("POST", "/api/v1/taraf/istisna/{kural_id}/onay"): "İstisna onayı ikinci Veri Yönetimi kişisindedir. Öneren onaylamaz.",
    ("POST", "/api/v1/taraf/{party_id}/sirket-kodu"): "Şirket kodu alt kaydı yazar. IBAN yanıtta maskelidir. Ana kart açmaz.",
    ("POST", "/api/v1/taraf/kimlik-bagla"): "VKN veya TCKN ile mevcut global kimliği bulur. Yeni kart açmaz. Numara dönmez.",
    ("POST", "/api/v1/taraf/steward"): "Belirsiz eşleşme kuyruğa girer. Birleştirme ayrı dört göz ister.",
    ("POST", "/api/v1/taraf/steward/{kayit_id}/sahiplen"): "Veri Yönetimi kuyruk kaydını üstlenir. Birleştirme bu uçta olmaz.",
    ("POST", "/api/v1/taraf/steward/{kayit_id}/birlestir"): "Birleştirme önerisi açar. Öneren kendi önerisini onaylamaz.",
    ("POST", "/api/v1/taraf/steward/{kayit_id}/birlestir-onay"): "Birleştirme ikinci kişi onayındadır. Öneren onaylayamaz.",
    ("POST", "/api/v1/taraf/steward/{kayit_id}/red"): "Belirsiz eşleşme reddedilir. Ana kart bu uçta onaylanmaz.",
    ("POST", "/api/v1/taraf/steward/{kayit_id}/bol"): "Kuyruk kaydı bölünür. Yeni aday kimlik taşımaz. Aktiflik yoktur.",
    ("POST", "/api/v1/taraf/{party_id}/dogrulama-kuyruk"): "Doğrulama kuyruğu kapalı sağlayıcıyı kullanır. Canlı kamu çağrısı yoktur.",
    ("POST", "/api/v1/taraf/olay/dagit"): "Olay dağıtımı varsayılan kapalıdır. Ana kart açmaz. Webhook sır dosyasındadır.",
    ("POST", "/api/v1/taraf/izleme/kos"): "İzleme işi varsayılan kapalıdır. Gerçek kişi bayrağı yasal dayanak ister.",
    ("POST", "/api/v1/taraf/izleme/dayanak"): "KVKK yasal dayanak önerisi açar. Yayın ayrı onay ucundadır. Bu uç ana kart yazmaz.",
    ("POST", "/api/v1/taraf/izleme/dayanak/{dayanak_id}/onay"): "Yasal dayanak ikinci KVKK kişisinin onayındadır. Öneren onaylamaz.",
}



def _write_routes(app):
    def walk(route):
        if type(route).__name__ == "_IncludedRouter":
            for child in route.original_router.routes:
                yield from walk(child)
            return
        methods = getattr(route, "methods", None) or set()
        endpoint = getattr(route, "endpoint", None)
        path = getattr(route, "path", None)
        if path and endpoint:
            for method in sorted(methods & {"POST", "PUT", "PATCH", "DELETE"}):
                yield method, path, inspect.unwrap(endpoint)

    for route in app.routes:
        yield from walk(route)


def _names(func, depth=0, seen=None):
    seen = seen or set()
    if not inspect.isfunction(func) or id(func) in seen or depth > 6:
        return set()
    seen.add(id(func))
    found = set(func.__code__.co_names)
    for name in list(found):
        target = func.__globals__.get(name)
        if inspect.isfunction(target):
            found |= _names(target, depth + 1, seen)
    return found


def _sql_owners() -> dict[str, set[str]]:
    found = {key: set() for key in SQL_PATTERNS}
    root = Path(__file__).resolve().parents[1] / "mdorm"
    for path in root.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            segment = ast.get_source_segment(source, node) or ""
            for key, pattern in SQL_PATTERNS.items():
                if pattern.search(segment):
                    found[key].add(node.name)
    return found


def test_yazma_yollari_dort_goz_veya_izin(client):
    seen = set()
    missing = []
    for method, path, endpoint in _write_routes(client.app):
        key = (method, path)
        seen.add(key)
        if _names(endpoint) & MARKERS:
            continue
        reason = WRITE_ALLOWLIST.get(key, "")
        if len(reason) < 40:
            missing.append(f"{method} {path}")
    stale = sorted(f"{method} {path}" for method, path in WRITE_ALLOWLIST if (method, path) not in seen)
    assert not missing, missing
    assert not stale, stale
    owners = _sql_owners()
    assert owners == SQL_OWNERS
