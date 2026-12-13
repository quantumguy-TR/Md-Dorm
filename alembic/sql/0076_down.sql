ALTER TABLE aktarim_kod DROP COLUMN IF EXISTS hedef_id;
UPDATE aktarim_kod SET durum = 'TEMIZ' WHERE durum = 'TERFI';
ALTER TABLE aktarim_kod DROP CONSTRAINT IF EXISTS aktarim_kod_durum_check;
ALTER TABLE aktarim_kod ADD CONSTRAINT aktarim_kod_durum_check CHECK (durum IN ('TEMIZ', 'SORUNLU', 'ATLANDI'));
DROP TABLE IF EXISTS uretim_firma_bag;
