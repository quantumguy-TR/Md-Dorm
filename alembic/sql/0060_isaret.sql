CREATE OR REPLACE FUNCTION mdorm_sentetik_isaret(p_tablo text, p_kimlik text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_json jsonb;
  v_yazar text;
  v_marker boolean := false;
  v_dogum bigint;
  v_xmin bigint;
  v_ozet text;
  v_dogum_satir text;
  v_xmin_txt text;
  v_ctid text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_tablo IS NULL OR p_kimlik IS NULL OR btrim(p_kimlik) = '' THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  IF EXISTS (SELECT 1 FROM public.sentetik_kayit WHERE tablo = p_tablo AND kimlik = p_kimlik) THEN
    v_json := public.mdorm_sentetik_satir_json(p_tablo, p_kimlik);
    IF v_json IS NOT NULL AND EXISTS (
      SELECT 1 FROM public.sentetik_kayit k
       WHERE k.tablo = p_tablo AND k.kimlik = p_kimlik
         AND k.dogum_satir IS NOT NULL
         AND k.dogum_satir = nullif(v_json->>'mdorm_dogum', '')
    ) THEN
      EXECUTE format(
        'SELECT xmin::text, ctid::text FROM public.%I AS t WHERE public.mdorm_sentetik_kimlik(%L, to_jsonb(t)) = $1',
        p_tablo, p_tablo
      ) INTO v_xmin_txt, v_ctid USING p_kimlik;
      UPDATE public.sentetik_kayit
         SET ozet = public.mdorm_sentetik_ozet(v_json),
             xmin_kayit = v_xmin_txt,
             ctid_kayit = v_ctid
       WHERE tablo = p_tablo AND kimlik = p_kimlik
         AND dogum_satir = nullif(v_json->>'mdorm_dogum', '');
      RETURN;
    END IF;
    DELETE FROM public.sentetik_kayit WHERE tablo = p_tablo AND kimlik = p_kimlik;
  END IF;
  IF p_tablo = 'contract_type' THEN
    NULL;
  ELSIF p_tablo = 'configurable_value' THEN
    NULL;
  ELSIF p_tablo IN (
    'party', 'party_identifier', 'party_role', 'party_company_link', 'altin_yasam', 'altin_yasam_iz',
    'grup_sirket', 'contract_card', 'representation_authority', 'org_unit',
    'bank_master', 'collection_channel', 'cash_position', 'finance_instrument',
    'cost_snapshot', 'price_node', 'quality_standard', 'brand', 'location',
    'logistics_service', 'customs_file', 'shared_service', 'hr_position', 'hr_employee',
    'training_catalog', 'rotation_record', 'payroll_reference', 'reporting_node',
    'product', 'bom_header', 'bom_line', 'routing_header', 'routing_operation',
    'product_lifecycle', 'fixed_asset', 'contract_template', 'contract_critical_date',
    'contract_obligation', 'contract_collateral_link', 'authority_document',
    'license_permit', 'kvkk_verbis', 'kvkk_processor_agreement', 'legal_dispute',
    'intellectual_property'
  ) THEN
    NULL;
  ELSE
    RAISE EXCEPTION 'sentetik tablo' USING ERRCODE = '42501';
  END IF;
  v_json := public.mdorm_sentetik_satir_json(p_tablo, p_kimlik);
  IF v_json IS NULL THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  v_yazar := COALESCE(v_json->>'requested_by', v_json->>'oneren', v_json->>'created_by');
  IF v_yazar IS NOT NULL AND v_yazar IS DISTINCT FROM v_actor THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  v_marker := COALESCE(v_json->>'title_raw', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'title', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'name', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'name_tr', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'reference_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'standard_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'gtip_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'product_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'component_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'registry_ref', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'basis_ref', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'id_value', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'gerekce', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'label', '') LIKE 'SENTETİK%';
  IF NOT v_marker AND p_tablo = 'hr_employee' THEN
    SELECT true INTO v_marker FROM public.hr_employee e
      JOIN public.party p ON p.id = e.party_id
     WHERE e.id = p_kimlik AND e.requested_by = v_actor AND p.title_raw LIKE 'SENTETİK%';
  END IF;
  IF NOT v_marker AND p_tablo = 'rotation_record' THEN
    SELECT true INTO v_marker FROM public.rotation_record r
      JOIN public.hr_employee e ON e.id = r.employee_id
      JOIN public.party p ON p.id = e.party_id
     WHERE r.id = p_kimlik AND r.requested_by = v_actor AND p.title_raw LIKE 'SENTETİK%';
  END IF;
  IF NOT v_marker AND p_tablo IN ('contract_critical_date', 'contract_collateral_link') THEN
    EXECUTE format(
      'SELECT true FROM public.%I k JOIN public.contract_card c ON c.id = k.contract_id WHERE k.id = $1 AND k.requested_by = $2 AND c.code LIKE ''SENTETIK-%%''',
      p_tablo
    ) INTO v_marker USING p_kimlik, v_actor;
  END IF;
  IF NOT v_marker AND p_tablo = 'kvkk_processor_agreement' THEN
    SELECT true INTO v_marker FROM public.kvkk_processor_agreement a
      JOIN public.kvkk_verbis v ON v.id = a.verbis_id
     WHERE a.id = p_kimlik AND a.requested_by = v_actor AND v.registry_ref LIKE 'SENTETIK-%';
  END IF;
  IF NOT v_marker AND p_tablo IN ('party_identifier', 'party_role', 'party_company_link', 'altin_yasam', 'altin_yasam_iz') THEN
    SELECT true INTO v_marker FROM public.party p
     WHERE p.id = v_json->>'party_id' AND p.title_raw LIKE 'SENTETİK%';
  END IF;
  IF NOT v_marker AND p_tablo = 'configurable_value' AND p_kimlik = 'SENTETIK' THEN
    RAISE EXCEPTION 'sentetik etiket' USING ERRCODE = '42501';
  END IF;
  IF NOT v_marker THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  SELECT dogum INTO v_dogum FROM public.sentetik_dogum WHERE tablo = p_tablo AND kimlik = p_kimlik;
  IF v_dogum IS NULL OR v_dogum IS DISTINCT FROM txid_current() THEN
    RAISE EXCEPTION 'sentetik onayli' USING ERRCODE = '42501';
  END IF;
  EXECUTE format(
    'SELECT xmin::text::bigint FROM public.%I AS t WHERE public.mdorm_sentetik_kimlik(%L, to_jsonb(t)) = $1',
    p_tablo, p_tablo
  ) INTO v_xmin USING p_kimlik;
  IF v_xmin IS DISTINCT FROM (txid_current() % 4294967296) THEN
    RAISE EXCEPTION 'sentetik onayli' USING ERRCODE = '42501';
  END IF;
  IF EXISTS (
    SELECT 1 FROM public.entity_version
     WHERE entity_type = p_tablo
       AND entity_id = p_kimlik
       AND xmin::text::bigint IS DISTINCT FROM (txid_current() % 4294967296)
  ) THEN
    RAISE EXCEPTION 'sentetik onayli' USING ERRCODE = '42501';
  END IF;
  v_dogum_satir := nullif(v_json->>'mdorm_dogum', '');
  IF v_dogum_satir IS NULL THEN
    RAISE EXCEPTION 'sentetik onayli' USING ERRCODE = '42501';
  END IF;
  EXECUTE format(
    'SELECT xmin::text, ctid::text FROM public.%I AS t WHERE public.mdorm_sentetik_kimlik(%L, to_jsonb(t)) = $1',
    p_tablo, p_tablo
  ) INTO v_xmin_txt, v_ctid USING p_kimlik;
  v_ozet := public.mdorm_sentetik_ozet(v_json);
  INSERT INTO public.sentetik_kayit (tablo, kimlik, ozet, dogum, dogum_satir, xmin_kayit, ctid_kayit)
  VALUES (p_tablo, p_kimlik, v_ozet, v_dogum, v_dogum_satir, v_xmin_txt, v_ctid)
  ON CONFLICT (tablo, kimlik) DO NOTHING;
END;
$$;

