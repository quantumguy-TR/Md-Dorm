DROP TRIGGER IF EXISTS istisna_yayin ON istisna_kural;
DROP FUNCTION IF EXISTS mdorm_istisna_yayin();
DROP TRIGGER IF EXISTS yasam_parti_esle ON altin_yasam;
DROP FUNCTION IF EXISTS mdorm_yasam_parti_esle();
DROP TRIGGER IF EXISTS party_yasam_esle ON party;
DROP FUNCTION IF EXISTS mdorm_party_yasam_esle();
DROP TABLE IF EXISTS olay_teslim;
DROP TABLE IF EXISTS izleme_kvkk_dayanak;
DELETE FROM altin_yasam_gecis WHERE onceki = 'yok' AND yeni = 'pasif';
