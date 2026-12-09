-- 0046 geri alınınca 0045 işlevleri ve yetkileri durur.

DROP FUNCTION IF EXISTS mdorm_parti_onay_yaz(text, text, text, text, text, text[], text[], text, integer, date, date, timestamptz);
DROP FUNCTION IF EXISTS mdorm_dayanak_oner(text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_kullanici_ac(text, text, text, text, text, boolean);
DROP FUNCTION IF EXISTS mdorm_kimlik_isle();

CREATE OR REPLACE FUNCTION mdorm_yasam_iz(
  p_party text, p_onceki text, p_yeni text, p_aktor text, p_pozisyon text, p_neden text, p_kaynak text, p_zaman timestamptz
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  kim text := md5(p_party || p_yeni || clock_timestamp()::text);
  tip text;
BEGIN
  INSERT INTO altin_yasam_iz (id, party_id, onceki, yeni, aktor, pozisyon, neden, kaynak, zaman)
  VALUES (kim, p_party, COALESCE(p_onceki, 'yok'), p_yeni, p_aktor, p_pozisyon, p_neden, p_kaynak, p_zaman);
  tip := CASE p_yeni
    WHEN 'aktif' THEN 'com.koyuncu.mdorm.taraf.aktiflesti'
    WHEN 'askida' THEN 'com.koyuncu.mdorm.taraf.askiya_alindi'
    ELSE 'com.koyuncu.mdorm.taraf.guncellendi'
  END;
  INSERT INTO olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
  VALUES (
    kim, tip, 'party:' || p_party,
    jsonb_build_object('party_id', p_party, 'durum', p_yeni),
    'BEKLIYOR', 0, p_zaman, p_zaman
  );
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_party_yasam_esle() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  eski text;
  hedef text;
BEGIN
  IF pg_trigger_depth() > 1 THEN
    RETURN NEW;
  END IF;
  SELECT durum INTO eski FROM altin_yasam WHERE party_id = NEW.id;
  IF NEW.status IN ('PASIF', 'ARSIV') THEN
    hedef := 'pasif';
  ELSIF NEW.status = 'BLOKE' THEN
    hedef := 'askida';
  ELSIF NEW.status = 'ONAY_BEKLIYOR' THEN
    hedef := 'dogrulanmamis_aday';
  ELSE
    hedef := 'aday';
  END IF;
  IF NEW.status = 'AKTIF' AND TG_OP = 'UPDATE' THEN
    RETURN NEW;
  END IF;
  IF TG_OP = 'INSERT' OR eski IS NULL THEN
    INSERT INTO altin_yasam (party_id, durum, guncelleme)
    VALUES (NEW.id, hedef, COALESCE(NEW.recorded_at, now()))
    ON CONFLICT (party_id) DO NOTHING;
    PERFORM mdorm_yasam_iz(NEW.id, 'yok', hedef, 'sistem', 'PARTI', 'ilk yasam satiri', 'esleme', COALESCE(NEW.recorded_at, now()));
    RETURN NEW;
  END IF;
  IF eski IN ('askida', 'pasif') THEN
    RETURN NEW;
  END IF;
  IF mdorm_yasam_sira(hedef) < mdorm_yasam_sira(eski) AND hedef IS DISTINCT FROM eski THEN
    UPDATE altin_yasam SET durum = hedef, guncelleme = now() WHERE party_id = NEW.id;
    PERFORM mdorm_yasam_iz(NEW.id, eski, hedef, 'sistem', 'PARTI', 'asagi esleme', 'esleme', now());
  END IF;
  RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_yasam_gec(
  p_party text, p_yeni text, p_aktor text, p_pozisyon text, p_neden text, p_kaynak text, p_id text, p_zaman timestamptz
) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  eski text;
  karsilik text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM party WHERE id = p_party) THEN
    RAISE EXCEPTION 'taraf yok' USING ERRCODE = '23503';
  END IF;
  SELECT durum INTO eski FROM altin_yasam WHERE party_id = p_party FOR UPDATE;
  IF eski IS NULL THEN
    eski := 'yok';
  END IF;
  IF eski = p_yeni THEN
    RETURN eski;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM altin_yasam_gecis WHERE onceki = eski AND yeni = p_yeni) THEN
    RAISE EXCEPTION 'gecis yok' USING ERRCODE = '23514';
  END IF;
  IF p_yeni = 'aktif' THEN
    IF p_kaynak IS DISTINCT FROM 'clm_altin_onay' THEN
      RAISE EXCEPTION 'aktivasyon clm' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM altin_sozlesme s WHERE s.mdorm_id = p_party) THEN
      RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
    END IF;
    UPDATE party
    SET approved_by = COALESCE(approved_by, p_aktor),
        approved_by_position = COALESCE(approved_by_position, p_pozisyon)
    WHERE id = p_party;
    IF NOT EXISTS (SELECT 1 FROM party WHERE id = p_party AND approved_by IS NOT NULL) THEN
      RAISE EXCEPTION 'aktivasyon onayci' USING ERRCODE = '42501';
    END IF;
  END IF;
  IF eski = 'yok' THEN
    INSERT INTO altin_yasam (party_id, durum, guncelleme) VALUES (p_party, p_yeni, p_zaman);
  ELSE
    UPDATE altin_yasam SET durum = p_yeni, guncelleme = p_zaman WHERE party_id = p_party;
  END IF;
  PERFORM mdorm_yasam_iz(p_party, eski, p_yeni, p_aktor, p_pozisyon, p_neden, p_kaynak, p_zaman);
  karsilik := CASE p_yeni
    WHEN 'aday' THEN 'TASLAK'
    WHEN 'dogrulanmamis_aday' THEN 'ONAY_BEKLIYOR'
    WHEN 'aktif' THEN 'AKTIF'
    WHEN 'askida' THEN 'BLOKE'
    WHEN 'pasif' THEN 'PASIF'
    ELSE 'TASLAK'
  END;
  UPDATE party SET status = karsilik WHERE id = p_party AND status IS DISTINCT FROM karsilik;
  RETURN eski;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_sozlesme_bagla(
  p_mdorm text, p_contract text, p_org text, p_aday text, p_zaman timestamptz
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
  INSERT INTO altin_sozlesme (mdorm_id, contract_id, organization_id, aday_id, olusturma)
  VALUES (p_mdorm, p_contract, p_org, p_aday, p_zaman)
  ON CONFLICT (mdorm_id, contract_id, organization_id) DO NOTHING;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_istisna_yayinla(p_id text, p_surum integer, p_onay text)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  oneren text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM app_user WHERE id = p_onay AND active) THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '23503';
  END IF;
  SELECT k.oneren INTO oneren FROM istisna_kural k WHERE k.id = p_id AND k.surum = p_surum;
  IF oneren IS NULL THEN
    RAISE EXCEPTION 'istisna yok' USING ERRCODE = '23503';
  END IF;
  IF p_onay = oneren THEN
    RAISE EXCEPTION 'istisna onayci' USING ERRCODE = '42501';
  END IF;
  UPDATE istisna_kural SET durum = 'IPTAL'
  WHERE id = p_id AND surum <> p_surum AND durum = 'YAYINDA';
  UPDATE istisna_kural SET durum = 'YAYINDA', onaylayan = p_onay
  WHERE id = p_id AND surum = p_surum AND durum = 'ONAY_BEKLIYOR';
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_dayanak_yayinla(p_id text, p_onay text)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  oneren text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM app_user WHERE id = p_onay AND active) THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '23503';
  END IF;
  SELECT d.oneren INTO oneren FROM izleme_kvkk_dayanak d WHERE d.id = p_id;
  IF oneren IS NULL OR p_onay = oneren THEN
    RAISE EXCEPTION 'dayanak onayci' USING ERRCODE = '42501';
  END IF;
  UPDATE izleme_kvkk_dayanak
  SET durum = 'YAYINDA', gecerli = true, onaylayan = p_onay
  WHERE id = p_id AND durum = 'ONAY_BEKLIYOR';
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_party_onayci_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
  IF current_user = 'mdorm_app'
     AND (NEW.approved_by IS DISTINCT FROM OLD.approved_by
          OR NEW.approved_by_position IS DISTINCT FROM OLD.approved_by_position) THEN
    RAISE EXCEPTION 'onayci kilit' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

GRANT EXECUTE ON FUNCTION mdorm_yasam_iz(text, text, text, text, text, text, text, timestamptz) TO PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_party_yasam_esle() TO PUBLIC;
REVOKE ALL ON FUNCTION mdorm_party_yasam_esle() FROM mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_party_yasam_esle() TO PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_party_onayci_kilit() TO PUBLIC;
REVOKE ALL ON FUNCTION mdorm_party_onayci_kilit() FROM mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_party_onayci_kilit() TO PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_yasam_sira(text) TO PUBLIC;

REVOKE ALL ON FUNCTION mdorm_yasam_gec(text, text, text, text, text, text, text, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_sozlesme_bagla(text, text, text, text, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_istisna_yayinla(text, integer, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_dayanak_yayinla(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_yasam_gec(text, text, text, text, text, text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_sozlesme_bagla(text, text, text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_istisna_yayinla(text, integer, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_dayanak_yayinla(text, text) TO mdorm_app;

GRANT INSERT ON app_user TO mdorm_app;
GRANT SELECT, INSERT, UPDATE ON izleme_kvkk_dayanak TO mdorm_app;
REVOKE UPDATE (approved_by, approved_by_position) ON party FROM mdorm_app;
