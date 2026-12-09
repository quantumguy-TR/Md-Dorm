UPDATE ref_sector
SET nexus_vertical = NULL
WHERE code IN ('07', '09', '90');

UPDATE ref_sector
SET logo_firm_note = 'Muhasebe teyidi bekliyor'
WHERE code = '09';

ALTER TABLE ref_sector
  DROP CONSTRAINT IF EXISTS ref_sector_nexus_vertical_chk;

ALTER TABLE ref_sector
  ADD CONSTRAINT ref_sector_nexus_vertical_chk
  CHECK (
    nexus_vertical IS NULL
    OR nexus_vertical IN ('kimya', 'otomotiv', 'arac_muayene', 'akaryakit', 'enerji', 'tarim', 'mermer')
  );
