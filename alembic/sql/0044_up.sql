-- 0040 geri doldurması her tarafı aktif saydı. Bu göç eşlemesi düzeltir.
-- party.status TASLAK -> aday
-- party.status ONAY_BEKLIYOR -> dogrulanmamis_aday
-- party.status BLOKE -> askida
-- party.status PASIF veya ARSIV -> pasif
-- party.status AKTIF ve altin_sozlesme bağı varsa -> aktif
-- party.status AKTIF ve sözleşme bağı yoksa -> aday
-- Tanınmayan durum -> aday
-- Finans kapısı party.status değil altin_yasam okur. Satır yoksa aktif değildir.

INSERT INTO altin_yasam_gecis (onceki, yeni) VALUES
  ('yok', 'pasif')
ON CONFLICT DO NOTHING;

INSERT INTO altin_yasam (party_id, durum, guncelleme)
SELECT p.id,
       CASE
         WHEN p.status = 'AKTIF' AND EXISTS (
           SELECT 1 FROM altin_sozlesme s WHERE s.mdorm_id = p.id
         ) THEN 'aktif'
         WHEN p.status = 'AKTIF' THEN 'aday'
         WHEN p.status = 'TASLAK' THEN 'aday'
         WHEN p.status = 'ONAY_BEKLIYOR' THEN 'dogrulanmamis_aday'
         WHEN p.status = 'BLOKE' THEN 'askida'
         WHEN p.status IN ('PASIF', 'ARSIV') THEN 'pasif'
         ELSE 'aday'
       END,
       p.recorded_at
FROM party p
ON CONFLICT (party_id) DO UPDATE
SET durum = EXCLUDED.durum,
    guncelleme = EXCLUDED.guncelleme;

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

CREATE TRIGGER party_yasam_esle
  AFTER INSERT OR UPDATE OF status, approved_by ON party
  FOR EACH ROW EXECUTE FUNCTION mdorm_party_yasam_esle();

CREATE OR REPLACE FUNCTION mdorm_yasam_parti_esle() RETURNS trigger
LANGUAGE plpgsql
SET search_path = public
AS $$
DECLARE
  karsilik text;
BEGIN
  IF NEW.durum = 'aktif' THEN
    IF NOT EXISTS (SELECT 1 FROM altin_sozlesme s WHERE s.mdorm_id = NEW.party_id) THEN
      RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (
      SELECT 1 FROM party p WHERE p.id = NEW.party_id AND p.approved_by IS NOT NULL
    ) THEN
      RAISE EXCEPTION 'aktivasyon onayci' USING ERRCODE = '42501';
    END IF;
  END IF;
  IF current_setting('mdorm.yasam_sync', true) = 'on' THEN
    RETURN NEW;
  END IF;
  PERFORM set_config('mdorm.yasam_sync', 'on', true);
  karsilik := CASE NEW.durum
    WHEN 'aday' THEN 'TASLAK'
    WHEN 'dogrulanmamis_aday' THEN 'ONAY_BEKLIYOR'
    WHEN 'aktif' THEN 'AKTIF'
    WHEN 'askida' THEN 'BLOKE'
    WHEN 'pasif' THEN 'PASIF'
    ELSE 'TASLAK'
  END;
  UPDATE party SET status = karsilik WHERE id = NEW.party_id AND status IS DISTINCT FROM karsilik;
  PERFORM set_config('mdorm.yasam_sync', '', true);
  RETURN NEW;
END;
$$;

CREATE TRIGGER yasam_parti_esle
  BEFORE INSERT OR UPDATE OF durum ON altin_yasam
  FOR EACH ROW EXECUTE FUNCTION mdorm_yasam_parti_esle();

CREATE OR REPLACE FUNCTION mdorm_istisna_yayin() RETURNS trigger
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
  IF NEW.durum = 'YAYINDA' AND (NEW.onaylayan IS NULL OR NEW.onaylayan = NEW.oneren) THEN
    RAISE EXCEPTION 'istisna onayci' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER istisna_yayin
  BEFORE INSERT OR UPDATE OF durum, onaylayan ON istisna_kural
  FOR EACH ROW EXECUTE FUNCTION mdorm_istisna_yayin();

CREATE TABLE izleme_kvkk_dayanak (
  id text PRIMARY KEY,
  metin text NOT NULL,
  gecerli boolean NOT NULL,
  kaydeden text NOT NULL,
  kayit timestamptz NOT NULL,
  CHECK (length(btrim(metin)) > 0)
);

CREATE TABLE olay_teslim (
  olay_id text NOT NULL REFERENCES olay_kutu (id),
  uc_id text NOT NULL,
  durum text NOT NULL CHECK (durum IN ('GONDERILDI', 'HATA')),
  deneme integer NOT NULL,
  zaman timestamptz NOT NULL,
  PRIMARY KEY (olay_id, uc_id)
);

GRANT SELECT, INSERT, UPDATE ON izleme_kvkk_dayanak, olay_teslim TO mdorm_app;
