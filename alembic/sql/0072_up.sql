-- 0.1.152. Doğum izi tetikleyicisi her eklemede tabloyu taramaz (toplu terfi yavaşlığı).
-- Sonuç aynıdır: yeni satırın cmin değeri ctid ile okunur.

CREATE OR REPLACE FUNCTION mdorm_satir_dogum_yaz() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
  v_komut text;
  v_uid text;
BEGIN
  IF TG_TABLE_NAME = 'configurable_value' AND (to_jsonb(NEW)->>'list_code') IS DISTINCT FROM 'SOZLESME_TURU' THEN
    RETURN NULL;
  END IF;
  v_kimlik := public.mdorm_sentetik_kimlik(TG_TABLE_NAME, to_jsonb(NEW));
  IF v_kimlik IS NULL OR btrim(v_kimlik) = '' THEN
    RETURN NULL;
  END IF;
  -- Yeni satır ctid ile doğrudan okunur (eskiden her eklemede tablonun tamamı taranıyordu).
  EXECUTE format('SELECT cmin::text FROM public.%I WHERE ctid = $1', TG_TABLE_NAME)
    INTO v_komut USING NEW.ctid;
  INSERT INTO public.sentetik_dogum (tablo, kimlik, dogum, komut)
  VALUES (TG_TABLE_NAME, v_kimlik, txid_current(), v_komut)
  ON CONFLICT (tablo, kimlik) DO UPDATE SET dogum = EXCLUDED.dogum, komut = EXCLUDED.komut;
  v_uid := gen_random_uuid()::text;
  EXECUTE format(
    'UPDATE public.%I SET mdorm_dogum = $1 WHERE ctid = $2 AND mdorm_dogum IS NULL',
    TG_TABLE_NAME
  ) USING v_uid, NEW.ctid;
  RETURN NULL;
END;
$$;

DO $sahip$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_owner') THEN
    ALTER FUNCTION mdorm_satir_dogum_yaz() OWNER TO mdorm_owner;
  END IF;
END
$sahip$;
