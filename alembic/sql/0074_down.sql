DROP INDEX IF EXISTS aktarim_kod_ust;
DROP INDEX IF EXISTS aktarim_kod_firma_kod;
DELETE FROM aktarim_kod WHERE veri_seti NOT IN ('masraf_merkezi', 'ozel_kod');
DELETE FROM aktarim_parti WHERE veri_seti NOT IN ('is_ortagi', 'masraf_merkezi', 'ozel_kod');
ALTER TABLE aktarim_kod DROP COLUMN IF EXISTS ust_kod;
ALTER TABLE aktarim_kod DROP CONSTRAINT IF EXISTS aktarim_kod_veri_seti_check;
ALTER TABLE aktarim_kod ADD CONSTRAINT aktarim_kod_veri_seti_check CHECK (veri_seti IN ('masraf_merkezi', 'ozel_kod'));
ALTER TABLE aktarim_parti DROP CONSTRAINT IF EXISTS aktarim_parti_veri_seti_check;
ALTER TABLE aktarim_parti ADD CONSTRAINT aktarim_parti_veri_seti_check CHECK (veri_seti IN ('is_ortagi', 'masraf_merkezi', 'ozel_kod'));
