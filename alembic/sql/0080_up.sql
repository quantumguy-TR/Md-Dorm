-- 0.1.166. Toplu aktarım: finans ana verisi (banka, banka hesabı, kasa, çek/senet, teminat).
-- Ara tablo aktarim_kod kullanılır; asıl tablolara geçiş yoktur. Önceki göçler durur.

ALTER TABLE aktarim_parti DROP CONSTRAINT IF EXISTS aktarim_parti_veri_seti_check;
ALTER TABLE aktarim_parti ADD CONSTRAINT aktarim_parti_veri_seti_check CHECK (veri_seti IN (
  'is_ortagi', 'masraf_merkezi', 'ozel_kod',
  'malzeme', 'urun_agaci', 'urun_agaci_satir', 'rota', 'rota_satir', 'is_istasyonu', 'sabit_kiymet',
  'banka', 'banka_hesabi', 'kasa', 'cek_senet', 'teminat'));

ALTER TABLE aktarim_kod DROP CONSTRAINT IF EXISTS aktarim_kod_veri_seti_check;
ALTER TABLE aktarim_kod ADD CONSTRAINT aktarim_kod_veri_seti_check CHECK (veri_seti IN (
  'masraf_merkezi', 'ozel_kod',
  'malzeme', 'urun_agaci', 'urun_agaci_satir', 'rota', 'rota_satir', 'is_istasyonu', 'sabit_kiymet',
  'banka', 'banka_hesabi', 'kasa', 'cek_senet', 'teminat'));
