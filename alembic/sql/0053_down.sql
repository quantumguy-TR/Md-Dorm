-- 0.1.127 iniş. 0052 tetiği ve 0051 aday bağlama geri gelir. ACL kopyası 0051 inişine kalır.

DROP FUNCTION IF EXISTS mdorm_kart_metin_dus(text);
DROP FUNCTION IF EXISTS mdorm_kart_kapi(text, text);
DROP FUNCTION IF EXISTS mdorm_kart_onay(text, text);

CREATE OR REPLACE FUNCTION mdorm_kart_aday_bagla(p_kart text, p_aday text, p_party text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_n int;
BEGIN
  PERFORM 1 FROM public.contract_card WHERE id = p_kart FOR UPDATE;
  UPDATE public.contract_card
  SET aktivasyon_party_id = p_party,
      party_a = CASE WHEN party_a = p_aday THEN p_party ELSE party_a END,
      party_b = CASE WHEN party_b = p_aday THEN p_party ELSE party_b END
  WHERE id = p_kart
    AND aktivasyon_aday_id = p_aday
    AND (aktivasyon_party_id IS NULL OR aktivasyon_party_id = p_party)
    AND karsi_taraf_id IS DISTINCT FROM p_party
    AND approved_by IS NOT NULL
    AND status IS DISTINCT FROM 'TASLAK';
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_aktivasyon_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_user = 'mdorm_owner' THEN
    RETURN NEW;
  END IF;
  IF TG_OP = 'UPDATE' AND (
    NEW.aktivasyon_party_id IS DISTINCT FROM OLD.aktivasyon_party_id
    OR NEW.aktivasyon_aday_id IS DISTINCT FROM OLD.aktivasyon_aday_id
  ) THEN
    RAISE EXCEPTION 'aktivasyon yazilamaz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS mdorm_aktivasyon_kilit ON contract_card;
CREATE TRIGGER mdorm_aktivasyon_kilit
  BEFORE UPDATE OF aktivasyon_party_id, aktivasyon_aday_id ON contract_card
  FOR EACH ROW EXECUTE FUNCTION mdorm_aktivasyon_kilit();
