DROP TRIGGER IF EXISTS mdorm_istek_oturum ON mdorm_istek;
DROP FUNCTION IF EXISTS mdorm_istek_oturum();
DROP FUNCTION IF EXISTS mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text);
ALTER TABLE mdorm_istek_nonce DROP COLUMN IF EXISTS oturum;
ALTER TABLE mdorm_istek_nonce DROP COLUMN IF EXISTS kullanildi;
