-- 0.1.124. Joker kart kapanır. Sevk edilmiş 0001-0049 durur.

ALTER TABLE olay_durum_iz ADD COLUMN IF NOT EXISTS gerekce text;

CREATE OR REPLACE FUNCTION mdorm_olay_koy(p_id text, p_tip text, p_konu text, p_govde jsonb, p_zaman timestamptz) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_tip IS NULL OR p_tip <> lower(p_tip) OR p_tip NOT IN (
    'com.koyuncu.mdorm.taraf.guncellendi',
    'com.koyuncu.mdorm.taraf.askiya_alindi',
    'com.koyuncu.mdorm.taraf.izleme_uyarisi'
  ) THEN
    RAISE EXCEPTION 'olay kaynak' USING ERRCODE = '42501';
  END IF;
  IF p_tip = 'com.koyuncu.mdorm.taraf.guncellendi' AND (
    p_govde IS NULL
    OR jsonb_typeof(p_govde->'party_id') IS DISTINCT FROM 'string'
    OR btrim(p_govde->>'party_id') = ''
  ) THEN
    RAISE EXCEPTION 'olay govde' USING ERRCODE = '22023';
  END IF;
  INSERT INTO public.olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
  VALUES (p_id, p_tip, p_konu, p_govde, 'BEKLIYOR', 0, p_zaman, p_zaman)
  ON CONFLICT (id) DO NOTHING;
END;
$$;


CREATE OR REPLACE FUNCTION mdorm_olay_durum(p_id text, p_durum text, p_deneme integer, p_sonraki timestamptz, p_hata text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
  v_durum text;
  v_tip text;
  v_yeni text;
BEGIN
  SELECT actor, roller INTO v_actor, v_roller FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_durum IS NOT NULL AND p_durum NOT IN ('BEKLIYOR', 'GONDERILDI', 'OLU') THEN
    RAISE EXCEPTION 'olay gecis' USING ERRCODE = '42501';
  END IF;
  SELECT durum, tip INTO v_durum, v_tip FROM public.olay_kutu WHERE id = p_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'olay yok' USING ERRCODE = '23503';
  END IF;
  v_yeni := COALESCE(p_durum, v_durum);
  IF v_yeni = 'OLU' THEN
    IF NOT public.mdorm_rol_var(v_roller, 'VERI_PLATFORMU') AND NOT public.mdorm_rol_var(v_roller, 'BT_YONETICISI') THEN
      RAISE EXCEPTION 'olay yetki' USING ERRCODE = '42501';
    END IF;
    IF p_hata IS NULL OR btrim(p_hata) = '' THEN
      RAISE EXCEPTION 'olay gerekce' USING ERRCODE = '42501';
    END IF;
  END IF;
  IF v_tip LIKE '%aktiflesti%' THEN
    IF NOT (v_durum = 'BEKLIYOR' AND v_yeni = 'GONDERILDI') THEN
      RAISE EXCEPTION 'olay gecis' USING ERRCODE = '42501';
    END IF;
  ELSIF NOT (v_durum = 'BEKLIYOR' AND v_yeni IN ('BEKLIYOR', 'GONDERILDI', 'OLU')) THEN
    RAISE EXCEPTION 'olay gecis' USING ERRCODE = '42501';
  END IF;
  UPDATE public.olay_kutu
  SET durum = v_yeni,
      deneme = COALESCE(p_deneme, deneme),
      sonraki = COALESCE(p_sonraki, sonraki),
      son_hata = p_hata
  WHERE id = p_id;
  INSERT INTO public.olay_durum_iz (id, olay_id, onceki, yeni, aktor, zaman, gerekce)
  VALUES (
    md5(clock_timestamp()::text || p_id || v_actor || v_yeni),
    p_id, v_durum, v_yeni, v_actor, clock_timestamp(), NULLIF(btrim(COALESCE(p_hata, '')), '')
  );
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_yasam_gec(
  p_party text, p_yeni text, p_aktor text, p_pozisyon text, p_neden text, p_kaynak text, p_id text, p_zaman timestamptz
) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  eski text;
  karsilik text;
  v_actor text;
  v_roller text;
  v_pozisyon text;
  v_n int;
BEGIN
  SELECT actor, roller, pozisyon INTO v_actor, v_roller, v_pozisyon FROM public.mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_kaynak NOT IN ('oturum', 'oidc', 'sistem', 'goc', 'clm', 'esleme') THEN
    RAISE EXCEPTION 'kaynak yok' USING ERRCODE = '22023';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.party WHERE id = p_party) THEN
    RAISE EXCEPTION 'taraf yok' USING ERRCODE = '23503';
  END IF;
  SELECT durum INTO eski FROM public.altin_yasam WHERE party_id = p_party FOR UPDATE;
  IF eski IS NULL THEN
    eski := 'yok';
  END IF;
  IF eski = p_yeni THEN
    RETURN eski;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.altin_yasam_gecis WHERE onceki = eski AND yeni = p_yeni) THEN
    RAISE EXCEPTION 'gecis yok' USING ERRCODE = '23514';
  END IF;
  IF p_yeni = 'aktif' THEN
    IF NOT EXISTS (
      SELECT 1
      FROM public.altin_sozlesme s
      JOIN public.contract_card c ON c.id = s.contract_id
      JOIN public.altin_aday a ON a.id = s.aday_id AND a.contract_id = s.contract_id
      JOIN public.altin_aday_karar k ON k.aday_id = a.id AND k.karar = 'ONAY'
      WHERE s.mdorm_id = p_party
        AND c.approved_by IS NOT NULL
        AND c.status IS DISTINCT FROM 'TASLAK'
        AND c.aktivasyon_party_id = p_party
        AND c.karsi_taraf_id IS DISTINCT FROM p_party
        AND (c.party_a = p_party OR c.party_b = p_party)
    ) THEN
      RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
    END IF;
    IF NOT public.mdorm_rol_var(v_roller, 'VERI_YONETIMI')
       AND NOT public.mdorm_rol_var(v_roller, 'ANA_VERI_BIRIMI')
       AND NOT public.mdorm_rol_var(v_roller, 'KVKK_SORUMLUSU') THEN
      RAISE EXCEPTION 'aktivasyon onayci' USING ERRCODE = '42501';
    END IF;
    PERFORM 1 FROM public.contract_card c
    WHERE c.id IN (SELECT s.contract_id FROM public.altin_sozlesme s WHERE s.mdorm_id = p_party)
    FOR UPDATE;
    UPDATE public.contract_card c
    SET aktivasyon_party_id = p_party
    WHERE c.id IN (SELECT s.contract_id FROM public.altin_sozlesme s WHERE s.mdorm_id = p_party)
      AND c.aktivasyon_party_id = p_party
      AND c.karsi_taraf_id IS DISTINCT FROM p_party
      AND (c.party_a = p_party OR c.party_b = p_party);
    GET DIAGNOSTICS v_n = ROW_COUNT;
    IF v_n <> 1 AND NOT EXISTS (
      SELECT 1 FROM public.contract_card c
      JOIN public.altin_sozlesme s ON s.contract_id = c.id
      WHERE s.mdorm_id = p_party AND c.aktivasyon_party_id = p_party
    ) THEN
      RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
    END IF;
    UPDATE public.party
    SET approved_by = v_actor,
        approved_by_position = v_pozisyon
    WHERE id = p_party;
  ELSIF NOT public.mdorm_rol_var(v_roller, 'VERI_YONETIMI') THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF eski = 'yok' THEN
    INSERT INTO public.altin_yasam (party_id, durum, guncelleme) VALUES (p_party, p_yeni, p_zaman);
  ELSE
    UPDATE public.altin_yasam SET durum = p_yeni, guncelleme = p_zaman WHERE party_id = p_party;
  END IF;
  PERFORM public.mdorm_yasam_iz(p_party, eski, p_yeni, v_actor, v_pozisyon, p_neden, p_kaynak, p_zaman);
  karsilik := CASE p_yeni
    WHEN 'aday' THEN 'TASLAK'
    WHEN 'dogrulanmamis_aday' THEN 'ONAY_BEKLIYOR'
    WHEN 'aktif' THEN 'AKTIF'
    WHEN 'askida' THEN 'BLOKE'
    WHEN 'pasif' THEN 'PASIF'
    ELSE 'TASLAK'
  END;
  UPDATE public.party SET status = karsilik WHERE id = p_party AND status IS DISTINCT FROM karsilik;
  RETURN eski;
END;
$$;



REVOKE ALL ON FUNCTION mdorm_party_yasam_esle() FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_party_onayci_kilit() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_party_yasam_esle() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_party_onayci_kilit() TO mdorm_app;
REVOKE ALL ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_olay_durum(text, text, integer, timestamptz, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_olay_durum(text, text, integer, timestamptz, text) TO mdorm_app;
