DROP TRIGGER IF EXISTS party_onayci_kilit ON party;
DROP FUNCTION IF EXISTS mdorm_party_onayci_kilit();

GRANT INSERT, UPDATE, DELETE ON altin_yasam TO mdorm_app;
GRANT SELECT, INSERT, UPDATE ON altin_sozlesme TO mdorm_app;
REVOKE DELETE, TRUNCATE ON altin_sozlesme FROM mdorm_app;
GRANT UPDATE, DELETE ON istisna_kural TO mdorm_app;
GRANT UPDATE (approved_by, approved_by_position) ON party TO mdorm_app;

DROP FUNCTION IF EXISTS mdorm_dayanak_yayinla(text, text);
DROP FUNCTION IF EXISTS mdorm_istisna_yayinla(text, integer, text);
DROP FUNCTION IF EXISTS mdorm_sozlesme_bagla(text, text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_yasam_gec(text, text, text, text, text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_yasam_iz(text, text, text, text, text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_yasam_sira(text);

ALTER TABLE istisna_kural DROP CONSTRAINT IF EXISTS istisna_onaylayan_fk;
ALTER TABLE steward_eslesme DROP COLUMN IF EXISTS survivor_id;
ALTER TABLE izleme_kvkk_dayanak DROP COLUMN IF EXISTS durum;
ALTER TABLE izleme_kvkk_dayanak DROP COLUMN IF EXISTS onaylayan;
ALTER TABLE izleme_kvkk_dayanak DROP COLUMN IF EXISTS oneren;

CREATE OR REPLACE FUNCTION mdorm_party_yasam_esle() RETURNS trigger
LANGUAGE plpgsql
SET search_path = public
AS $$
DECLARE
  hedef text;
BEGIN
  IF current_setting('mdorm.yasam_sync', true) = 'on' THEN
    RETURN NEW;
  END IF;
  PERFORM set_config('mdorm.yasam_sync', 'on', true);
  IF NEW.status = 'AKTIF'
     AND NEW.approved_by IS NOT NULL
     AND EXISTS (SELECT 1 FROM altin_sozlesme s WHERE s.mdorm_id = NEW.id) THEN
    hedef := 'aktif';
  ELSIF NEW.status = 'ONAY_BEKLIYOR' THEN
    hedef := 'dogrulanmamis_aday';
  ELSIF NEW.status = 'BLOKE' THEN
    hedef := 'askida';
  ELSIF NEW.status IN ('PASIF', 'ARSIV') THEN
    hedef := 'pasif';
  ELSE
    hedef := 'aday';
  END IF;
  INSERT INTO altin_yasam (party_id, durum, guncelleme)
  VALUES (NEW.id, hedef, COALESCE(NEW.recorded_at, now()))
  ON CONFLICT (party_id) DO UPDATE
  SET durum = EXCLUDED.durum, guncelleme = EXCLUDED.guncelleme
  WHERE altin_yasam.durum IS DISTINCT FROM EXCLUDED.durum;
  PERFORM set_config('mdorm.yasam_sync', '', true);
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS yasam_parti_esle ON altin_yasam;
CREATE TRIGGER yasam_parti_esle
  BEFORE INSERT OR UPDATE OF durum ON altin_yasam
  FOR EACH ROW EXECUTE FUNCTION mdorm_yasam_parti_esle();
