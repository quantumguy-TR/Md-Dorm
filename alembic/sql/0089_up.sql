-- 0.1.187: yabancı iş ortağı doğrulaması (02.01.2027). Ülke sicilleri ve KDV servislerine (VIES, ANAF, ARES, PRH,
-- Brønnøysund, UID, beyaz liste, Annuaire des Entreprises, GLEIF, HMRC, Companies House) ya da indirilmiş açık veri
-- dosyasına sorulan numaranın sonucu. Her sorgu tarihli, değiştirilemez bir satırdır; güncel durum son satırdır.
-- Satır iş ortağı altın kaydını değiştirmez. party_id, numara ya da Logo kart kodu MD-DORM'daki karta bağlanabildiyse dolar.
CREATE TABLE IF NOT EXISTS dis_dogrulama (
  id text PRIMARY KEY,
  kaynak text NOT NULL CHECK (kaynak IN ('VIES', 'ANAF', 'FR_RNE', 'CZ_ARES', 'PL_WL', 'FI_PRH', 'NO_BRREG', 'CH_UID',
                                          'GLEIF', 'GB_HMRC', 'GB_CH', 'ACIK_VERI')),
  ulke char(2) NOT NULL,
  numara text NOT NULL,
  giden_numara text NOT NULL,
  numara_turu text NOT NULL DEFAULT '',
  sorgu_zamani timestamptz NOT NULL,
  sonuc text NOT NULL CHECK (sonuc IN ('GECERLI', 'GECERSIZ', 'BULUNAMADI', 'FAAL_DEGIL', 'SERVIS_YOK', 'HATA')),
  faal boolean,
  unvan text NOT NULL DEFAULT '',
  adres text NOT NULL DEFAULT '',
  durum_metni text NOT NULL DEFAULT '',
  resmi_no text NOT NULL DEFAULT '',
  firma_no text NOT NULL DEFAULT '',
  kart_kodu text NOT NULL DEFAULT '',
  karttaki_unvan text NOT NULL DEFAULT '',
  unvan_benzerlik numeric(5, 2),
  party_id text REFERENCES party (id),
  http_durum integer NOT NULL DEFAULT 0,
  ham jsonb NOT NULL DEFAULT '{}'::jsonb,
  kaydeden text NOT NULL
);
CREATE INDEX IF NOT EXISTS dis_dogrulama_anahtar ON dis_dogrulama (kaynak, ulke, giden_numara, sorgu_zamani DESC);
CREATE INDEX IF NOT EXISTS dis_dogrulama_party ON dis_dogrulama (party_id) WHERE party_id IS NOT NULL;

GRANT SELECT, INSERT ON dis_dogrulama TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON dis_dogrulama FROM mdorm_app;
