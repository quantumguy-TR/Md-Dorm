ALTER TABLE ref_sector DROP CONSTRAINT IF EXISTS ref_sector_nexus_vertical_chk;

UPDATE ref_sector
SET nexus_vertical = 'grup'
WHERE code = '07';

UPDATE ref_sector
SET nexus_vertical = 'otomotiv / grup',
    logo_firm_note = 'teyit'
WHERE code = '09';

UPDATE ref_sector
SET nexus_vertical = 'grup'
WHERE code = '90';
