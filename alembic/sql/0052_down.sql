-- 0.1.126 iniş. 0051 hakları bu dosyada genişletilmez.

DROP TRIGGER IF EXISTS mdorm_aktivasyon_kilit ON contract_card;
DROP FUNCTION IF EXISTS mdorm_aktivasyon_kilit();
DROP TABLE IF EXISTS olcum_kaydi;
ALTER TABLE party DROP COLUMN IF EXISTS kredi_esik;
ALTER TABLE party DROP COLUMN IF EXISTS segment;
