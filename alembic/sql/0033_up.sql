CREATE TABLE altin_aday (
  id text PRIMARY KEY,
  kaynak text NOT NULL CHECK (kaynak = 'BP-CLM'),
  contract_id text NOT NULL,
  organization_id text NOT NULL,
  tur text NOT NULL CHECK (tur IN ('TUZEL', 'GERCEK')),
  unvan_aday text NOT NULL,
  vkn_aday text[] NOT NULL DEFAULT '{}',
  mersis_aday text[] NOT NULL DEFAULT '{}',
  tckn_aday text[] NOT NULL DEFAULT '{}',
  kaynak_turu text NOT NULL CHECK (kaynak_turu = 'OCR'),
  teyit_gerekli boolean NOT NULL CHECK (teyit_gerekli),
  cari_eslesme_var boolean NOT NULL,
  eksik_kimlik boolean NOT NULL,
  durum text NOT NULL CHECK (durum IN ('BEKLIYOR', 'ONERI', 'EKSIK_KIMLIK', 'YENI', 'BAGLANDI', 'RED')),
  sonuc text NOT NULL CHECK (sonuc IN ('YENI', 'BAGLANDI', 'RED', 'BEKLIYOR')),
  scope_sektor text[] NOT NULL,
  scope_firma text[] NOT NULL,
  talep_eden text NOT NULL,
  oneren text,
  oneri_yontem text CHECK (oneri_yontem IS NULL OR oneri_yontem IN ('YENI', 'BAGLA', 'RED')),
  oneri_mdorm_id text,
  oneri_zamani timestamptz,
  mdorm_id text,
  resmi_unvan text,
  yontem text,
  guven text,
  esik numeric,
  karar_veren text,
  karar_zamani timestamptz,
  olusturma timestamptz NOT NULL,
  guncelleme timestamptz NOT NULL,
  idem_anahtar text NOT NULL,
  govde_ozet text NOT NULL,
  CHECK (esik IS NULL)
);

CREATE UNIQUE INDEX altin_aday_idem ON altin_aday (idem_anahtar);
CREATE INDEX altin_aday_durum ON altin_aday (durum, guncelleme);

CREATE TABLE altin_aday_karar (
  id text PRIMARY KEY,
  aday_id text NOT NULL,
  karar text NOT NULL CHECK (karar IN ('ONERI', 'ONAY')),
  yontem text NOT NULL CHECK (yontem IN ('YENI', 'BAGLA', 'RED')),
  mdorm_id text,
  karar_veren text NOT NULL,
  karar_zamani timestamptz NOT NULL
);

CREATE UNIQUE INDEX altin_aday_karar_onay
  ON altin_aday_karar (aday_id) WHERE karar = 'ONAY';

CREATE TABLE altin_sozlesme (
  mdorm_id text NOT NULL,
  contract_id text NOT NULL,
  organization_id text NOT NULL,
  aday_id text NOT NULL,
  olusturma timestamptz NOT NULL,
  PRIMARY KEY (mdorm_id, contract_id, organization_id)
);

CREATE TRIGGER altin_aday_no_delete BEFORE DELETE ON altin_aday
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER altin_aday_no_truncate BEFORE TRUNCATE ON altin_aday
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER altin_karar_no_delete BEFORE DELETE ON altin_aday_karar
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER altin_karar_no_truncate BEFORE TRUNCATE ON altin_aday_karar
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER altin_sozlesme_no_delete BEFORE DELETE ON altin_sozlesme
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER altin_sozlesme_no_truncate BEFORE TRUNCATE ON altin_sozlesme
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON altin_aday TO mdorm_app;
GRANT SELECT, INSERT ON altin_aday_karar TO mdorm_app;
GRANT SELECT, INSERT, UPDATE ON altin_sozlesme TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON altin_aday_karar FROM mdorm_app;
REVOKE DELETE, TRUNCATE ON altin_aday, altin_sozlesme FROM mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_altin_karar_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP <> 'INSERT' THEN
    RAISE EXCEPTION 'karar satiri degismez' USING ERRCODE = '42501';
  END IF;
  IF NEW.karar = 'ONAY' AND NOT EXISTS (
    SELECT 1 FROM altin_aday_karar
    WHERE aday_id = NEW.aday_id
      AND karar = 'ONERI'
      AND karar_veren <> NEW.karar_veren
  ) THEN
    RAISE EXCEPTION 'onay satiri onerensiz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER altin_karar_kilit
  BEFORE INSERT OR UPDATE OR DELETE ON altin_aday_karar
  FOR EACH ROW EXECUTE FUNCTION mdorm_altin_karar_kilit();

CREATE OR REPLACE FUNCTION mdorm_altin_aday_sonuc() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND OLD.sonuc <> 'BEKLIYOR' AND NEW.sonuc IS DISTINCT FROM OLD.sonuc THEN
    RAISE EXCEPTION 'altin aday karari degismez' USING ERRCODE = '42501';
  END IF;
  IF TG_OP = 'UPDATE' AND NEW.sonuc IS DISTINCT FROM OLD.sonuc AND NEW.sonuc IN ('YENI', 'BAGLANDI', 'RED') THEN
    IF NEW.karar_veren IS NULL OR NEW.oneren IS NULL OR NEW.karar_veren = NEW.oneren THEN
      RAISE EXCEPTION 'altin aday dort goz ister' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (
      SELECT 1 FROM altin_aday_karar
      WHERE aday_id = NEW.id
        AND karar = 'ONAY'
        AND karar_veren = NEW.karar_veren
        AND karar_veren IS DISTINCT FROM NEW.oneren
        AND yontem = NEW.oneri_yontem
    ) THEN
      RAISE EXCEPTION 'altin aday onay kaydi yok' USING ERRCODE = '42501';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER altin_aday_sonuc
  BEFORE UPDATE ON altin_aday
  FOR EACH ROW EXECUTE FUNCTION mdorm_altin_aday_sonuc();
