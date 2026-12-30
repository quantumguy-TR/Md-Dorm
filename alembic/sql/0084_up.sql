-- 0.1.176: fraud.com KYB Radar ücretsiz arama sonucu sicil kaynağı olarak eklenir (30.12.2026).
ALTER TABLE party_sicil DROP CONSTRAINT party_sicil_kaynak_check;
ALTER TABLE party_sicil ADD CONSTRAINT party_sicil_kaynak_check
  CHECK (kaynak IN ('TOBB_SIRKET_KARTI', 'APIVOM_ATLAS_MERSIS', 'ELLE', 'KYB_RADAR_ARAMA'));
