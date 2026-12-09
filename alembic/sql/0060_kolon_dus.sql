ALTER TABLE sentetik_kayit DROP COLUMN IF EXISTS dogum_satir;
ALTER TABLE sentetik_kayit DROP COLUMN IF EXISTS xmin_kayit;
ALTER TABLE sentetik_kayit DROP COLUMN IF EXISTS ctid_kayit;

DO $kolon$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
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
    'intellectual_property', 'contract_type', 'configurable_value'
  ]
  LOOP
    EXECUTE format('ALTER TABLE public.%I DROP COLUMN IF EXISTS mdorm_dogum', t);
  END LOOP;
END
$kolon$;