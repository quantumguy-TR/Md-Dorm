DO $$
BEGIN
  IF to_regclass('public.altin_aday') IS NOT NULL AND (SELECT count(*) FROM altin_aday) > 0 THEN
    RAISE EXCEPTION '0035 geri alma kuyruk dolu. Once kuyrugu kapatin.';
  END IF;
END $$;

DROP FUNCTION IF EXISTS mdorm_altin_oneri(text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_altin_onay(text, timestamptz, text, text, text, text, text);
DROP FUNCTION IF EXISTS mdorm_oznitelik_karar_ekle(text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_denetim_ekle(text, text, text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_actor();
DROP FUNCTION IF EXISTS mdorm_istek_ac(text, text, text, text);
DROP FUNCTION IF EXISTS mdorm_bilet_kur(text);
DROP TABLE IF EXISTS mdorm_istek;
DROP TABLE IF EXISTS mdorm_bilet;
