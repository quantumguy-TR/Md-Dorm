DROP TRIGGER IF EXISTS oznitelik_talep_eden_kilit ON oznitelik_tanimi;
DROP FUNCTION IF EXISTS mdorm_talep_eden_kilit();
DROP FUNCTION IF EXISTS mdorm_bilet_uygun(text);
DROP FUNCTION IF EXISTS mdorm_istek_ac(text, text);
DROP TABLE IF EXISTS mdorm_istek_nonce;
