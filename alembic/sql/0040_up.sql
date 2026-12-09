-- İlerleyen altın kayıt yaşamı. Geçiş tablosu veridir. Aktiflik yalnız CLM onay kaynağındadır.

CREATE TABLE altin_yasam (
  party_id text PRIMARY KEY REFERENCES party (id),
  durum text NOT NULL CHECK (durum IN ('aday', 'dogrulanmamis_aday', 'aktif', 'askida', 'pasif')),
  guncelleme timestamptz NOT NULL
);

CREATE TABLE altin_yasam_gecis (
  onceki text NOT NULL,
  yeni text NOT NULL,
  PRIMARY KEY (onceki, yeni)
);

INSERT INTO altin_yasam_gecis (onceki, yeni) VALUES
  ('yok', 'aday'),
  ('yok', 'dogrulanmamis_aday'),
  ('yok', 'aktif'),
  ('aday', 'dogrulanmamis_aday'),
  ('aday', 'aktif'),
  ('aday', 'pasif'),
  ('dogrulanmamis_aday', 'aday'),
  ('dogrulanmamis_aday', 'aktif'),
  ('dogrulanmamis_aday', 'pasif'),
  ('aktif', 'askida'),
  ('aktif', 'pasif'),
  ('askida', 'pasif'),
  ('askida', 'aktif');

CREATE TABLE altin_yasam_iz (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  onceki text NOT NULL,
  yeni text NOT NULL,
  aktor text NOT NULL,
  pozisyon text NOT NULL,
  neden text NOT NULL,
  kaynak text NOT NULL,
  zaman timestamptz NOT NULL
);

CREATE OR REPLACE FUNCTION mdorm_altin_yasam_gec(
  p_party text,
  p_yeni text,
  p_aktor text,
  p_pozisyon text,
  p_neden text,
  p_kaynak text,
  p_id text,
  p_zaman timestamptz
) RETURNS text
LANGUAGE plpgsql
SET search_path = public
AS $$
DECLARE
  eski text;
BEGIN
  SELECT durum INTO eski FROM altin_yasam WHERE party_id = p_party FOR UPDATE;
  IF eski IS NULL THEN
    eski := 'yok';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM altin_yasam_gecis WHERE onceki = eski AND yeni = p_yeni) THEN
    RAISE EXCEPTION 'gecis yok' USING ERRCODE = '23514';
  END IF;
  IF p_yeni = 'aktif' AND p_kaynak IS DISTINCT FROM 'clm_altin_onay' THEN
    RAISE EXCEPTION 'aktivasyon clm' USING ERRCODE = '42501';
  END IF;
  IF eski = 'yok' THEN
    INSERT INTO altin_yasam (party_id, durum, guncelleme) VALUES (p_party, p_yeni, p_zaman);
  ELSE
    UPDATE altin_yasam SET durum = p_yeni, guncelleme = p_zaman WHERE party_id = p_party;
  END IF;
  INSERT INTO altin_yasam_iz (id, party_id, onceki, yeni, aktor, pozisyon, neden, kaynak, zaman)
  VALUES (p_id, p_party, eski, p_yeni, p_aktor, p_pozisyon, p_neden, p_kaynak, p_zaman);
  RETURN eski;
END;
$$;

REVOKE ALL ON FUNCTION mdorm_altin_yasam_gec(text, text, text, text, text, text, text, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_altin_yasam_gec(text, text, text, text, text, text, text, timestamptz) TO mdorm_app;
GRANT SELECT, INSERT, UPDATE ON altin_yasam TO mdorm_app;
GRANT SELECT, INSERT ON altin_yasam_iz TO mdorm_app;
REVOKE UPDATE ON altin_yasam_iz FROM mdorm_app;
GRANT SELECT ON altin_yasam_gecis TO mdorm_app;

INSERT INTO altin_yasam (party_id, durum, guncelleme)
SELECT id, 'aktif', recorded_at FROM party
ON CONFLICT (party_id) DO NOTHING;
