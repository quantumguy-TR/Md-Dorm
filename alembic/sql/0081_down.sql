DROP TABLE IF EXISTS kisi_kurum_bag_olay;
DROP TABLE IF EXISTS kisi_kurum_bag;
DELETE FROM party_role WHERE role_type = 'BIREYSEL_MUSTERI';
ALTER TABLE party_role DROP CONSTRAINT party_role_role_type_check;
ALTER TABLE party_role ADD CONSTRAINT party_role_role_type_check CHECK (role_type IN (
  'MUSTERI', 'TEDARIKCI', 'LOJISTIK', 'BANKA', 'KAMU',
  'BAYI', 'OEM', 'GUMRUK_MUSAVIRI',
  'LOJISTIK_KARGO', 'LOJISTIK_NAKLIYE', 'LOJISTIK_NAVLUN', 'LOJISTIK_DEPO',
  'LOJISTIK_SATINALMA', 'LOJISTIK_SATIS'
));
ALTER TABLE party_kimlik_dogrulama DROP CONSTRAINT IF EXISTS party_kimlik_dogrulama_yontem_check;
ALTER TABLE party_kimlik_dogrulama ADD CONSTRAINT party_kimlik_dogrulama_yontem_check
  CHECK (yontem IN ('KPS', 'EDEVLET_ONAY', 'KYC_SAGLAYICI', 'BELGE_ELLE'));
