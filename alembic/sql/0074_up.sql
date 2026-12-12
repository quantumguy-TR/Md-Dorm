-- 0.1.155. Toplu aktarım: üretim ana verisi (malzeme, ürün ağacı, rota, iş istasyonu, sabit kıymet).
-- Ara tablo aktarim_kod kullanılır; üst kod (reçete, rota, ana ürün) için sütun eklenir. 0001-0073 durur.

ALTER TABLE aktarim_parti DROP CONSTRAINT IF EXISTS aktarim_parti_veri_seti_check;
ALTER TABLE aktarim_parti ADD CONSTRAINT aktarim_parti_veri_seti_check CHECK (veri_seti IN (
  'is_ortagi', 'masraf_merkezi', 'ozel_kod',
  'malzeme', 'urun_agaci', 'urun_agaci_satir', 'rota', 'rota_satir', 'is_istasyonu', 'sabit_kiymet'));

ALTER TABLE aktarim_kod DROP CONSTRAINT IF EXISTS aktarim_kod_veri_seti_check;
ALTER TABLE aktarim_kod ADD CONSTRAINT aktarim_kod_veri_seti_check CHECK (veri_seti IN (
  'masraf_merkezi', 'ozel_kod',
  'malzeme', 'urun_agaci', 'urun_agaci_satir', 'rota', 'rota_satir', 'is_istasyonu', 'sabit_kiymet'));

ALTER TABLE aktarim_kod ADD COLUMN IF NOT EXISTS ust_kod text NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS aktarim_kod_firma_kod ON aktarim_kod (veri_seti, firma_no, kod);
CREATE INDEX IF NOT EXISTS aktarim_kod_ust ON aktarim_kod (veri_seti, firma_no, ust_kod);
