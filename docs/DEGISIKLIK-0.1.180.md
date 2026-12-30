# MDORM 0.1.180.dev0 değişiklikleri (30.12.2026)

**Sorun:** 0.1.179 canlıda `mdorm altin-isaret oner --kuru` dakikalarca sürdü. Kural, 8.252 kartın her biri için aktarım satırlarına dört ayrı alt sorgu atıyordu. `aktarim_satir.party_id` üzerinde indeks olmadığından her alt sorgu yaklaşık 106 bin satırı baştan sona taradı.

**Düzeltme:**

- ALTIN-KAYIT-1 sorgusu yeniden yazıldı. Aktarım satırları, VKN, risk önerisi, risk kararı ve firma bağı artık kart başına alt sorguyla değil, her biri tek geçişte toplanıp kartlarla birleştiriliyor. Onay ekranının yeniden kontrolü yalnız seçilen kartları okuyor.
- Göç 0086_aktarim_party_idx eklendi: `aktarim_satir (party_id, durum)` üzerinde kısmi indeks (yalnız `party_id` dolu satırlar).
- Kuralın davranışı ve sonuçları değişmedi.
