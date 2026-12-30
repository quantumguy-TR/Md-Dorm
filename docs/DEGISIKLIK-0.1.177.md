# MDORM 0.1.177.dev0 değişiklikleri

0.1.176 KYB taramasının ilk gerçek koşusunda bulunan hata düzeltildi (30.12.2026).

- fraud.com KYB Radar `terkin` ve `mahkeme` bayraklarının `party_sicil_serh.tur` kısıtında karşılığı yok; bu yüzden ilk terkin bayraklı kartta tarama durdu. Artık bu iki bayrak `DIGER` türüyle yazılır, asıl bayrak açıklamada kalır ("KYB Radar süren risk bayrağı: TERKIN"). Şema değişmez.
- Süren terkin bayrağı durum metnine eklenir ("AKTIF (TERKIN BAYRAGI)"); RISK-KURAL-2'nin R2 (sicil kapalı) kuralı bunu görür.
- Tek kartın yazım hatası artık taramayı durdurmaz: işlem geri alınır, `hata` ve `yazim_hatasi` sayılır, sonraki karta geçilir.
- `kyb-tara --risk` bütün KYB sicilli kartlarda risk kurallarını çalıştırır (yalnız o koşudakilerde değil); değişmeyen sonuç ikinci kez yazılmaz.
