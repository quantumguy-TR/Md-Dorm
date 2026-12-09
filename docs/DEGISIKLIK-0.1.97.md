# MDORM 0.1.97.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.96 durur. Head `0029_alan_katalog` durur. Kaynak: `Koyuncu_Grup_Merkezi_Ana_Veri_Yapisi_v2.xlsx`, `41_Uctan_Uca_ERP_Konsepti_v0.1.md`, `41a_ERP_Konsept_Matrisi_v0.1.xlsx`.

## İçe aktarılan

- 13 alan kartı. İş kodu belgede yok; ad metni anahtardır.
- 63 öznitelik. Tip, zorunluluk ve doğrulama belgede yok.
- 10 kural ailesi: R1 Sözleşme limit kartı, R2 Yetki Matrisi bantları (L01–L23, Avro), R3 Görevler ayrılığı (GA-01…12), R4 Parametre Kataloğu (PRM) ve operasyon eşikleri, R5 Mevzuat kuralları (VUK ve vergi), R6 Kalite ve güvenlik hard-stop, R7 Müşteri risk kategorisi ve blokaj (A/B/C/D), R8 Ana veri doğrulama ve tekillik, R9 Bakım tetikleyicileri ve varlık eşikleri, R10 Bow-tie KCI eşikleri (ihlal = 0) → bulgu kartı.
- 30 olay: EV-MD-01, EV-MD-02, EV-MD-03, EV-CT-01, EV-CT-02, EV-RL-01, EV-SD-01, EV-SD-02, EV-SD-03, EV-PO-01, EV-PR-01, EV-PR-02, EV-PR-03, EV-QM-01, EV-QM-02, EV-MN-01, EV-MN-02, EV-ST-01, EV-ST-02, EV-FI-01, EV-FI-02, EV-FI-03, EV-FI-04, EV-FI-05, EV-FI-06, EV-FI-07, EV-FI-08, EV-FI-09, EV-FA-01, EV-KC-01.
- 60 KCI kimliği. Belge 74 KCI der. Yazılan aralık ve eğik çizgi açıldı. 14 kimliğin kodu belgede yok; uydurulmadı.

## Belgede yok, eklenmedi

- 14 KCI kimliğinin kodu.
- 63 özniteliğin tipi, zorunluluğu ve doğrulaması.
- PRM değerleri, eşik değerleri, VKN listesi, pozisyon kodları, ödeme matrisi. Kural adındaki atıf değer değildir. `KCI-ALF-3` notu `vade`, `KCI-TAH-1` notu `limit`, `KCI-ODE-2` notu `90 gün` parametre tablosuna yazılmadı.

## Davranış

- Yeni öznitelik tanımı kod değişikliği olmadan açılır. Tip `metin`, `tam_sayi`, `tarih` veya `mantiksal` olur. Yayın dört gözdür: talebi açan yayınlayamaz.
- Değer `oznitelik_deger` tablosuna yazılır. `party`, `product`, `org_unit` ve diğer mevcut ana veri tablolarına sütun eklenmez.
- Belgeden gelen özniteliğe, tipi belgede yokken değer yazılmaz.
