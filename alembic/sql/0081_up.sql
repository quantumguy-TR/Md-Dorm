-- 0.1.169. Tekil kişi kartı ile kurum (şirket) arasındaki yetkili/ortak bağı (14.12.2026 kullanıcı isteği).
-- Bir gerçek kişi tek party kaydıdır; kurumdaki rolü (imza yetkilisi, ortak, mümessil, denetçi) bağ satırıyla tutulur.
-- Bağ ve durum olayları yalnız eklenir; güncel durum son olaydır. Önceki göçler durur.

ALTER TABLE party_role DROP CONSTRAINT party_role_role_type_check;
ALTER TABLE party_role ADD CONSTRAINT party_role_role_type_check CHECK (role_type IN (
  'MUSTERI', 'TEDARIKCI', 'LOJISTIK', 'BANKA', 'KAMU',
  'BAYI', 'OEM', 'GUMRUK_MUSAVIRI',
  'LOJISTIK_KARGO', 'LOJISTIK_NAKLIYE', 'LOJISTIK_NAVLUN', 'LOJISTIK_DEPO',
  'LOJISTIK_SATINALMA', 'LOJISTIK_SATIS',
  'BIREYSEL_MUSTERI'
));

ALTER TABLE party_kimlik_dogrulama DROP CONSTRAINT IF EXISTS party_kimlik_dogrulama_yontem_check;
ALTER TABLE party_kimlik_dogrulama ADD CONSTRAINT party_kimlik_dogrulama_yontem_check
  CHECK (yontem IN ('KPS', 'EDEVLET_ONAY', 'KYC_SAGLAYICI', 'BELGE_ELLE', 'SICIL_CAPRAZ'));

CREATE TABLE kisi_kurum_bag (
  id text PRIMARY KEY,
  kisi_party_id text NOT NULL REFERENCES party (id),
  kurum_party_id text NOT NULL REFERENCES party (id),
  sicil_kisi_id text REFERENCES party_sicil_kisi (id),
  rol text NOT NULL CHECK (rol IN ('IMZA_YETKILISI', 'ORTAK', 'MUMESSIL', 'DENETCI')),
  temsil_sekli text NOT NULL DEFAULT '',
  yetki_baslangic date,
  yetki_bitis date,
  pay_yuzde numeric,
  eslesme text NOT NULL CHECK (eslesme IN ('MASKE_AD', 'TAM_KIMLIK', 'ELLE')),
  kaynak text NOT NULL DEFAULT '',
  zaman timestamptz NOT NULL,
  kaydeden text NOT NULL,
  CHECK (kisi_party_id <> kurum_party_id),
  CHECK (yetki_bitis IS NULL OR yetki_baslangic IS NULL OR yetki_bitis >= yetki_baslangic)
);
CREATE UNIQUE INDEX kisi_kurum_bag_sicil ON kisi_kurum_bag (kisi_party_id, sicil_kisi_id) WHERE sicil_kisi_id IS NOT NULL;
CREATE INDEX kisi_kurum_bag_kisi ON kisi_kurum_bag (kisi_party_id);
CREATE INDEX kisi_kurum_bag_kurum ON kisi_kurum_bag (kurum_party_id);

CREATE TABLE kisi_kurum_bag_olay (
  id text PRIMARY KEY,
  bag_id text NOT NULL REFERENCES kisi_kurum_bag (id),
  durum text NOT NULL CHECK (durum IN ('ONERI', 'AKTIF', 'PASIF', 'REDDEDILDI')),
  neden text NOT NULL DEFAULT '',
  zaman timestamptz NOT NULL,
  kaydeden text NOT NULL,
  pozisyon text NOT NULL DEFAULT ''
);
CREATE INDEX kisi_kurum_bag_olay_bag ON kisi_kurum_bag_olay (bag_id, zaman);

CREATE TRIGGER kisi_kurum_bag_no_update BEFORE UPDATE OR DELETE ON kisi_kurum_bag FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER kisi_kurum_bag_no_truncate BEFORE TRUNCATE ON kisi_kurum_bag FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER kisi_kurum_bag_olay_no_update BEFORE UPDATE OR DELETE ON kisi_kurum_bag_olay FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER kisi_kurum_bag_olay_no_truncate BEFORE TRUNCATE ON kisi_kurum_bag_olay FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

GRANT SELECT, INSERT ON kisi_kurum_bag, kisi_kurum_bag_olay TO mdorm_app;
