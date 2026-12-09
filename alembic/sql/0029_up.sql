CREATE TABLE alan_karti (
  id text PRIMARY KEY,
  sira integer NOT NULL UNIQUE,
  ad text NOT NULL UNIQUE,
  kod_durumu text NOT NULL,
  kaynak text NOT NULL
);

CREATE TABLE oznitelik_tanimi (
  id text PRIMARY KEY,
  alan_karti_id text NOT NULL REFERENCES alan_karti (id),
  sira integer,
  ad text NOT NULL,
  tip text NOT NULL,
  zorunluluk text NOT NULL,
  dogrulama text NOT NULL,
  kaynak text NOT NULL,
  durum text NOT NULL,
  surum integer NOT NULL,
  talep_eden text NOT NULL,
  talep_pozisyon text NOT NULL,
  yayinlayan text,
  created_at timestamptz NOT NULL,
  UNIQUE (alan_karti_id, ad, surum),
  CHECK (durum IN ('ONAY_BEKLIYOR', 'YAYIN', 'IADE'))
);

CREATE UNIQUE INDEX oznitelik_acik_ad
  ON oznitelik_tanimi (alan_karti_id, ad)
  WHERE durum = 'ONAY_BEKLIYOR';

CREATE TABLE oznitelik_deger (
  id text PRIMARY KEY,
  oznitelik_id text NOT NULL REFERENCES oznitelik_tanimi (id),
  varlik_turu text NOT NULL,
  varlik_id text NOT NULL,
  deger_metin text NOT NULL,
  kaydeden text NOT NULL,
  kayit_zamani timestamptz NOT NULL
);

CREATE TABLE kural_ailesi (
  kod text PRIMARY KEY,
  ad text NOT NULL,
  kaynak text NOT NULL,
  mekanizma text NOT NULL,
  surecler text NOT NULL,
  ornek_kci text NOT NULL,
  sistem_sonucu text NOT NULL,
  nerede text NOT NULL
);

CREATE TABLE olay_katalogu (
  kod text PRIMARY KEY,
  ad text NOT NULL,
  yayinci text NOT NULL,
  aboneler text NOT NULL,
  ana_veri_anahtari text NOT NULL,
  tetiklenen_kural text NOT NULL
);

CREATE TABLE kci_kimlik (
  kod text PRIMARY KEY,
  belge_notu text NOT NULL
);

CREATE TABLE katalog_bosluk (
  konu text PRIMARY KEY,
  bulunan integer,
  beklenen integer,
  eksik integer NOT NULL,
  not_metin text NOT NULL
);

CREATE OR REPLACE FUNCTION mdorm_oznitelik_yayin_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.durum = 'YAYIN' AND (
    NEW.ad IS DISTINCT FROM OLD.ad
    OR NEW.tip IS DISTINCT FROM OLD.tip
    OR NEW.zorunluluk IS DISTINCT FROM OLD.zorunluluk
    OR NEW.dogrulama IS DISTINCT FROM OLD.dogrulama
    OR NEW.surum IS DISTINCT FROM OLD.surum
    OR NEW.alan_karti_id IS DISTINCT FROM OLD.alan_karti_id
  ) THEN
    RAISE EXCEPTION 'yayinlanan oznitelik degismez';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER oznitelik_yayin_kilit
  BEFORE UPDATE ON oznitelik_tanimi
  FOR EACH ROW EXECUTE FUNCTION mdorm_oznitelik_yayin_kilit();

CREATE TRIGGER alan_karti_no_delete BEFORE DELETE ON alan_karti
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER oznitelik_tanimi_no_delete BEFORE DELETE ON oznitelik_tanimi
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER oznitelik_deger_no_delete BEFORE DELETE ON oznitelik_deger
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER kural_ailesi_no_delete BEFORE DELETE ON kural_ailesi
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER olay_katalogu_no_delete BEFORE DELETE ON olay_katalogu
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER kci_kimlik_no_delete BEFORE DELETE ON kci_kimlik
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER katalog_bosluk_no_delete BEFORE DELETE ON katalog_bosluk
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT ON alan_karti, kural_ailesi, olay_katalogu, kci_kimlik, katalog_bosluk TO mdorm_app;
GRANT SELECT, INSERT, UPDATE ON oznitelik_tanimi, oznitelik_deger TO mdorm_app;
REVOKE DELETE, TRUNCATE ON
  alan_karti, oznitelik_tanimi, oznitelik_deger, kural_ailesi, olay_katalogu, kci_kimlik, katalog_bosluk
  FROM mdorm_app;
