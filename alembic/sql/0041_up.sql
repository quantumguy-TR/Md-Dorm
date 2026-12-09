-- İstisna matrisi ve şirket kodu alt kaydı. Eşik satırı yoktur; değer veridir.

CREATE TABLE istisna_kural (
  id text NOT NULL,
  surum integer NOT NULL,
  sirket_kodu text NOT NULL,
  islem_turu text NOT NULL,
  kanal text NOT NULL,
  tutar_esik numeric,
  para_birimi char(3),
  gecerli_bas date NOT NULL,
  gecerli_son date NOT NULL,
  durum text NOT NULL CHECK (durum IN ('TASLAK', 'ONAY_BEKLIYOR', 'YAYINDA', 'IPTAL')),
  oneren text NOT NULL,
  onaylayan text,
  olusturma timestamptz NOT NULL,
  PRIMARY KEY (id, surum),
  CHECK (gecerli_son >= gecerli_bas),
  CHECK (onaylayan IS NULL OR onaylayan <> oneren),
  CHECK (tutar_esik IS NULL OR tutar_esik >= 0)
);

CREATE TABLE sirket_kodu (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  sirket_kodu text NOT NULL,
  vade_gun integer,
  kredi_limit numeric,
  para_birimi char(3),
  iban text,
  erp_hesap text,
  durum text NOT NULL CHECK (durum IN ('aktif', 'pasif')),
  olusturan text NOT NULL,
  olusturma timestamptz NOT NULL,
  UNIQUE (party_id, sirket_kodu)
);

GRANT SELECT, INSERT, UPDATE ON istisna_kural, sirket_kodu TO mdorm_app;
