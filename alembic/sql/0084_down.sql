-- Geri dönüşte KYB satırları kalırsa kısıt eklenemez; önce o satırların kaldırılması ayrı karardır.
ALTER TABLE party_sicil DROP CONSTRAINT party_sicil_kaynak_check;
ALTER TABLE party_sicil ADD CONSTRAINT party_sicil_kaynak_check
  CHECK (kaynak IN ('TOBB_SIRKET_KARTI', 'APIVOM_ATLAS_MERSIS', 'ELLE')) NOT VALID;
