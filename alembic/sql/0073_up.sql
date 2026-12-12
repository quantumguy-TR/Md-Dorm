-- 0.1.154. Tüzel kişi ticaret sicili kaydı ve yetkilileri (12 Aralık 2026 kararı).
-- Her sorgu tarihli ve değiştirilemez bir satırdır; güncel kayıt son sorgudur.
-- Yetkili ve ortak kimlik numarası yalnız maskeli tutulur.
-- Kaynak öncelikle TOBB Şirket Kartı web servisi (KTO yönlendirmesi, 12.12.2026); Apivom yedek.

CREATE TABLE IF NOT EXISTS party_sicil (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  kaynak text NOT NULL CHECK (kaynak IN ('TOBB_SIRKET_KARTI', 'APIVOM_ATLAS_MERSIS', 'ELLE')),
  kart text NOT NULL DEFAULT '',
  evidence_id text,
  sorgu_zamani timestamptz NOT NULL,
  unvan text NOT NULL DEFAULT '',
  mersis_no text NOT NULL DEFAULT '',
  vergi_no text NOT NULL DEFAULT '',
  sicil_no text NOT NULL DEFAULT '',
  sicil_mudurlugu text NOT NULL DEFAULT '',
  isletme_turu text NOT NULL DEFAULT '',
  firma_nevi text NOT NULL DEFAULT '',
  firma_nevi_alt text NOT NULL DEFAULT '',
  merkez_sube text NOT NULL DEFAULT '',
  sube_merkez_mersis text NOT NULL DEFAULT '',
  kurulus_tescil date,
  terkin_tescil date,
  durum text NOT NULL DEFAULT '',
  adres text NOT NULL DEFAULT '',
  il text NOT NULL DEFAULT '',
  ilce text NOT NULL DEFAULT '',
  sermaye text NOT NULL DEFAULT '',
  nace_ana text NOT NULL DEFAULT '',
  vergi_dairesi text NOT NULL DEFAULT '',
  ise_baslama date,
  faaliyet_konusu text NOT NULL DEFAULT '',
  internet_sitesi text NOT NULL DEFAULT '',
  iflas_konkordato text NOT NULL DEFAULT '',
  sube_sayisi integer,
  ham jsonb NOT NULL DEFAULT '{}'::jsonb,
  bulunamadi boolean NOT NULL DEFAULT false,
  kaydeden text NOT NULL
);
CREATE INDEX IF NOT EXISTS party_sicil_party ON party_sicil (party_id, sorgu_zamani DESC);

CREATE TABLE IF NOT EXISTS party_sicil_kisi (
  id text PRIMARY KEY,
  sicil_id text NOT NULL REFERENCES party_sicil (id),
  tur text NOT NULL CHECK (tur IN ('YETKILI', 'ORTAK', 'DENETCI')),
  sira integer NOT NULL,
  kimlik_maskeli text NOT NULL DEFAULT '',
  ad_unvan text NOT NULL DEFAULT '',
  gorev text NOT NULL DEFAULT '',
  temsil_sekli text NOT NULL DEFAULT '',
  yetki_baslangic date,
  yetki_suresi text NOT NULL DEFAULT '',
  musterek text NOT NULL DEFAULT '',
  pay text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS party_sicil_kisi_sicil ON party_sicil_kisi (sicil_id, tur, sira);

-- Günlük sorgu harcaması, sağlayıcı ve para birimiyle (TOBB TL, Apivom USD).
CREATE TABLE IF NOT EXISTS sicil_butce_gun (
  kaynak text NOT NULL,
  gun date NOT NULL,
  harcanan numeric(14, 2) NOT NULL DEFAULT 0,
  sorgu integer NOT NULL DEFAULT 0,
  PRIMARY KEY (kaynak, gun)
);

DROP TRIGGER IF EXISTS party_sicil_no_update ON party_sicil;
CREATE TRIGGER party_sicil_no_update BEFORE UPDATE OR DELETE ON party_sicil FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS party_sicil_no_truncate ON party_sicil;
CREATE TRIGGER party_sicil_no_truncate BEFORE TRUNCATE ON party_sicil FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS party_sicil_kisi_no_update ON party_sicil_kisi;
CREATE TRIGGER party_sicil_kisi_no_update BEFORE UPDATE OR DELETE ON party_sicil_kisi FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS party_sicil_kisi_no_truncate ON party_sicil_kisi;
CREATE TRIGGER party_sicil_kisi_no_truncate BEFORE TRUNCATE ON party_sicil_kisi FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

REVOKE ALL ON party_sicil, party_sicil_kisi FROM PUBLIC;
GRANT SELECT, INSERT ON party_sicil, party_sicil_kisi TO mdorm_app;
REVOKE ALL ON sicil_butce_gun FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON sicil_butce_gun TO mdorm_app;
