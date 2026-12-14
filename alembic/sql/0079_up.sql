-- 0.1.163. TOBB Şirket Kartı 01-04 alanlarının tamamı (14 Aralık 2026 kullanıcı isteği, KTO yönlendirmesi).
-- Kart 02: UAVT adres kodu, yapısal adres, sermaye tutarı ve para birimi, bütün NACE kodları.
-- Kart 03: yetki bitişi ve kapsamı, kişi türü, "tanımsız" temsil şeklinde teyit işareti, pay tutarı/yüzdesi.
-- Kart 04: iflas, konkordato, tasfiye, kayyım, tedbir, rehin, haciz şerhleri ve şubeler ayrı satır.
-- Gerçek kişi (14 Aralık 2026 kullanıcı isteği): şahıs işletmesi (tacir) MERSİS/TOBB kaydı aynı sicil
-- tablolarında tutulur (kayit_turu = SAHIS_ISLETMESI); ticari mümessil/vekil kişi türü ve velayet, vesayet,
-- yasal danışmanlık ehliyet şerhleri eklenir. Ticari kaydı olmayan bireysel kişi için yalnız kimlik
-- doğrulama SONUCU tutulur (party_kimlik_dogrulama): KVKK veri en azlığı gereği anne/baba adı, doğum yeri,
-- medeni hal ve kimlik kartı seri numarası saklanmaz.
-- Bütün sicil ve doğrulama satırları değiştirilemez; yeni sorgu yeni satır açar.

ALTER TABLE party_sicil ADD COLUMN IF NOT EXISTS uavt_kodu text NOT NULL DEFAULT '';
ALTER TABLE party_sicil ADD COLUMN IF NOT EXISTS mahalle text NOT NULL DEFAULT '';
ALTER TABLE party_sicil ADD COLUMN IF NOT EXISTS posta_kodu text NOT NULL DEFAULT '';
ALTER TABLE party_sicil ADD COLUMN IF NOT EXISTS sermaye_tutar numeric;
ALTER TABLE party_sicil ADD COLUMN IF NOT EXISTS sermaye_para_birimi text NOT NULL DEFAULT '';
ALTER TABLE party_sicil ADD COLUMN IF NOT EXISTS nace_kodlari text[] NOT NULL DEFAULT '{}';
ALTER TABLE party_sicil ADD COLUMN IF NOT EXISTS ortaklik_notu text NOT NULL DEFAULT '';
ALTER TABLE party_sicil ADD COLUMN IF NOT EXISTS kayit_turu text NOT NULL DEFAULT ''
  CHECK (kayit_turu IN ('', 'SIRKET', 'SAHIS_ISLETMESI'));

ALTER TABLE party_sicil_kisi DROP CONSTRAINT IF EXISTS party_sicil_kisi_tur_check;
ALTER TABLE party_sicil_kisi ADD CONSTRAINT party_sicil_kisi_tur_check
  CHECK (tur IN ('YETKILI', 'ORTAK', 'DENETCI', 'MUMESSIL'));

ALTER TABLE party_sicil_kisi ADD COLUMN IF NOT EXISTS kisi_turu text NOT NULL DEFAULT ''
  CHECK (kisi_turu IN ('', 'GERCEK', 'TUZEL'));
ALTER TABLE party_sicil_kisi ADD COLUMN IF NOT EXISTS yetki_bitis date;
ALTER TABLE party_sicil_kisi ADD COLUMN IF NOT EXISTS yetki_kapsami text NOT NULL DEFAULT '';
ALTER TABLE party_sicil_kisi ADD COLUMN IF NOT EXISTS teyit_gerekir boolean NOT NULL DEFAULT false;
ALTER TABLE party_sicil_kisi ADD COLUMN IF NOT EXISTS pay_tutar numeric;
ALTER TABLE party_sicil_kisi ADD COLUMN IF NOT EXISTS pay_yuzde numeric;

CREATE TABLE IF NOT EXISTS party_sicil_serh (
  id text PRIMARY KEY,
  sicil_id text NOT NULL REFERENCES party_sicil (id),
  sira integer NOT NULL,
  tur text NOT NULL CHECK (tur IN ('IFLAS', 'KONKORDATO', 'TASFIYE', 'KAYYIM', 'TEDBIR', 'REHIN', 'HACIZ',
                                   'VELAYET', 'VESAYET', 'YASAL_DANISMANLIK', 'DIGER')),
  aciklama text NOT NULL DEFAULT '',
  karar_tarihi date,
  muhlet_bitis date,
  mahkeme text NOT NULL DEFAULT '',
  durum text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS party_sicil_serh_sicil ON party_sicil_serh (sicil_id, tur, sira);

CREATE TABLE IF NOT EXISTS party_sicil_sube (
  id text PRIMARY KEY,
  sicil_id text NOT NULL REFERENCES party_sicil (id),
  sira integer NOT NULL,
  mersis_no text NOT NULL DEFAULT '',
  unvan text NOT NULL DEFAULT '',
  sicil_no text NOT NULL DEFAULT '',
  sicil_mudurlugu text NOT NULL DEFAULT '',
  adres text NOT NULL DEFAULT '',
  il text NOT NULL DEFAULT '',
  ilce text NOT NULL DEFAULT '',
  durum text NOT NULL DEFAULT '',
  kurulus_tescil date,
  terkin_tescil date
);
CREATE INDEX IF NOT EXISTS party_sicil_sube_sicil ON party_sicil_sube (sicil_id, sira);

DROP TRIGGER IF EXISTS party_sicil_serh_no_update ON party_sicil_serh;
CREATE TRIGGER party_sicil_serh_no_update BEFORE UPDATE OR DELETE ON party_sicil_serh FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS party_sicil_serh_no_truncate ON party_sicil_serh;
CREATE TRIGGER party_sicil_serh_no_truncate BEFORE TRUNCATE ON party_sicil_serh FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS party_sicil_sube_no_update ON party_sicil_sube;
CREATE TRIGGER party_sicil_sube_no_update BEFORE UPDATE OR DELETE ON party_sicil_sube FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS party_sicil_sube_no_truncate ON party_sicil_sube;
CREATE TRIGGER party_sicil_sube_no_truncate BEFORE TRUNCATE ON party_sicil_sube FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

-- Bireysel kişi kimlik doğrulaması (KPS, e-Devlet onaylı paylaşım ya da yetkili KYC sağlayıcısı).
-- Yalnız sonuç ve eşleşme işaretleri; kimlik numarası party_identifier'da kalır, burada tutulmaz.
CREATE TABLE IF NOT EXISTS party_kimlik_dogrulama (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  yontem text NOT NULL CHECK (yontem IN ('KPS', 'EDEVLET_ONAY', 'KYC_SAGLAYICI', 'BELGE_ELLE')),
  saglayici text NOT NULL DEFAULT '',
  sonuc text NOT NULL CHECK (sonuc IN ('DOGRULANDI', 'ESLESMEDI', 'VEFAT', 'BULUNAMADI', 'HATA')),
  ad_soyad_eslesti boolean,
  dogum_tarihi_eslesti boolean,
  kimlik_karti_gecerli boolean,
  yabanci_kimlik boolean NOT NULL DEFAULT false,
  uavt_kodu text NOT NULL DEFAULT '',
  il text NOT NULL DEFAULT '',
  ilce text NOT NULL DEFAULT '',
  dayanak text NOT NULL CHECK (dayanak IN ('SOZLESME', 'KANUNI_YUKUMLULUK', 'ACIK_RIZA', 'MESRU_MENFAAT')),
  dayanak_ref text NOT NULL DEFAULT '',
  kanit_ref text NOT NULL DEFAULT '',
  zaman timestamptz NOT NULL,
  kaydeden text NOT NULL,
  pozisyon text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS party_kimlik_dogrulama_party ON party_kimlik_dogrulama (party_id, zaman DESC);
DROP TRIGGER IF EXISTS party_kimlik_dogrulama_no_update ON party_kimlik_dogrulama;
CREATE TRIGGER party_kimlik_dogrulama_no_update BEFORE UPDATE OR DELETE ON party_kimlik_dogrulama FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS party_kimlik_dogrulama_no_truncate ON party_kimlik_dogrulama;
CREATE TRIGGER party_kimlik_dogrulama_no_truncate BEFORE TRUNCATE ON party_kimlik_dogrulama FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

REVOKE ALL ON party_sicil_serh, party_sicil_sube, party_kimlik_dogrulama FROM PUBLIC;
GRANT SELECT, INSERT ON party_sicil_serh, party_sicil_sube, party_kimlik_dogrulama TO mdorm_app;
