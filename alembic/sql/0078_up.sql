-- 0.1.161. Ürün ağacı bağında "teyit bekleyen satır" sayısı (14 Aralık 2026 kararı):
-- Logo satır türü 1 ve 3 bileşen olarak alınmadı; bu satırları olan reçete üretim teyidine kadar eksik sayılır.
-- 0001-0077 durur.

ALTER TABLE uretim_firma_bag ADD COLUMN IF NOT EXISTS teyit_bekleyen_satir integer NOT NULL DEFAULT 0;

UPDATE uretim_firma_bag b
   SET teyit_bekleyen_satir = s.adet
  FROM (
    SELECT firma_no, ust_kod, count(*) AS adet
      FROM aktarim_kod
     WHERE veri_seti = 'urun_agaci_satir' AND durum <> 'ATLANDI'
       AND coalesce(ham->>'satir_turu', '0') NOT IN ('0', '4')
     GROUP BY 1, 2
  ) s
 WHERE b.tablo = 'bom_header' AND b.firma_no = s.firma_no AND b.logo_kod = s.ust_kod;
