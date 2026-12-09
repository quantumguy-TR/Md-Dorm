-- Sözleşme belgesi, madde çıkarımı ve alan önerisi. contract_card düşürülmez.

CREATE TABLE contract_blob (
  sha256 char(64) PRIMARY KEY,
  mime text NOT NULL,
  size_bytes bigint NOT NULL,
  storage_key text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE contract_document (
  id text PRIMARY KEY,
  contract_id text NOT NULL REFERENCES contract_card (id),
  contract_version integer NOT NULL,
  sha256 char(64) NOT NULL REFERENCES contract_blob (sha256),
  data_class text NOT NULL CHECK (data_class IN ('TICARI', 'KISISEL')),
  text_layer boolean NOT NULL,
  page_count integer NOT NULL,
  ocr_status text NOT NULL,
  scope_firma text[] NOT NULL,
  scope_sektor text[] NOT NULL,
  uploaded_by text NOT NULL,
  uploaded_at timestamptz NOT NULL,
  UNIQUE (contract_id, sha256)
);

CREATE TABLE clause_extract (
  id text PRIMARY KEY,
  document_id text NOT NULL REFERENCES contract_document (id),
  page_no integer NOT NULL,
  label text NOT NULL,
  body text NOT NULL,
  library_code text,
  confidence numeric(4,3) NOT NULL,
  rule_version text NOT NULL
);

CREATE TABLE field_proposal (
  id text PRIMARY KEY,
  document_id text NOT NULL REFERENCES contract_document (id),
  contract_id text NOT NULL REFERENCES contract_card (id),
  field_code text NOT NULL,
  value_text text NOT NULL,
  masked_value text NOT NULL,
  value_sha char(64) NOT NULL,
  confidence numeric(4,3) NOT NULL,
  page_no integer,
  clause_ref text,
  dogrulama text NOT NULL,
  data_class text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE field_decision (
  id text PRIMARY KEY,
  proposal_id text NOT NULL UNIQUE REFERENCES field_proposal (id),
  decision text NOT NULL CHECK (decision IN ('KABUL', 'DUZELTME', 'RED')),
  corrected_masked text,
  corrected_sha char(64),
  actor text NOT NULL,
  actor_position text NOT NULL,
  decided_at timestamptz NOT NULL
);

CREATE TABLE clm_field_map (
  field_code text NOT NULL,
  catalog_version text NOT NULL,
  clm_product text NOT NULL,
  screen_label text NOT NULL,
  mdorm_target text NOT NULL,
  data_class text NOT NULL,
  note text NOT NULL,
  PRIMARY KEY (field_code, catalog_version)
);

INSERT INTO clm_field_map (field_code, catalog_version, clm_product, screen_label, mdorm_target, data_class, note) VALUES
  ('TARAF_UNVAN', '2026-11-12', 'SECILMEDI', 'Taraf unvanı', 'party.title_raw', 'TICARI', 'Ekran adı yapılandırmadır. CLM ürünü seçilmedi. Hukuki görüş değildir.'),
  ('TARAF_VKN', '2026-11-12', 'SECILMEDI', 'VKN', 'party_identifier.VKN', 'TICARI', 'Biçim REVIEW. Resmi MERSİS/GİB eşleşmesi değildir.'),
  ('TARAF_MERSIS', '2026-11-12', 'SECILMEDI', 'MERSİS no', 'party_identifier.MERSIS', 'TICARI', '16 hane biçim. Kontrol basamağı yoktur.'),
  ('TARAF_TCKN', '2026-11-12', 'SECILMEDI', 'TCKN', 'party_identifier.TCKN', 'KISISEL', 'Yanıt ve denetim maskelidir.'),
  ('IMZA_TARIHI', '2026-11-12', 'SECILMEDI', 'İmza tarihi', 'signature_snapshot.legal_at', 'TICARI', 'Öneri. İmza geçerliliği kontrol edilmez.'),
  ('BASLANGIC', '2026-11-12', 'SECILMEDI', 'Başlangıç', 'contract_card.valid_from', 'TICARI', 'Öneri. Kapı durumu değişmez.'),
  ('BITIS', '2026-11-12', 'SECILMEDI', 'Bitiş', 'contract_card.valid_to', 'TICARI', 'Öneri.'),
  ('SURE', '2026-11-12', 'SECILMEDI', 'Süre', 'contract_card.term', 'TICARI', 'Hedef alan henüz kart sütunu değildir.'),
  ('YENILEME', '2026-11-12', 'SECILMEDI', 'Yenileme', 'contract_card.renewal', 'TICARI', 'Hedef alan henüz kart sütunu değildir.'),
  ('TUTAR', '2026-11-12', 'SECILMEDI', 'Tutar', 'contract_card.amount', 'TICARI', 'Öneri. ERP yazımı yoktur.'),
  ('PARA_BIRIMI', '2026-11-12', 'SECILMEDI', 'Para birimi', 'contract_card.currency', 'TICARI', 'Öneri.'),
  ('CEZA', '2026-11-12', 'SECILMEDI', 'Cezai şart', 'clause.ceza', 'TICARI', 'Metinde yoksa üretilmez.'),
  ('SLA', '2026-11-12', 'SECILMEDI', 'Hizmet seviyesi', 'clause.sla', 'TICARI', 'Metinde yoksa üretilmez.'),
  ('FESIH_BILDIRIM', '2026-11-12', 'SECILMEDI', 'Fesih bildirimi', 'clause.fesih_gun', 'TICARI', 'Öneri.'),
  ('UYGULANACAK_HUKUK', '2026-11-12', 'SECILMEDI', 'Uygulanacak hukuk', 'clause.hukuk', 'TICARI', 'Bilgi. Hukuki görüş değildir.'),
  ('YETKILI_MAHKEME', '2026-11-12', 'SECILMEDI', 'Yetkili mahkeme', 'clause.mahkeme', 'TICARI', 'Bilgi. Hukuki görüş değildir.')
ON CONFLICT (field_code, catalog_version) DO NOTHING;

CREATE OR REPLACE FUNCTION mdorm_belge_no_update() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'sözleşme belgesi değiştirilemez' USING ERRCODE = '42501';
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_document_meta_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.id IS DISTINCT FROM OLD.id
     OR NEW.contract_id IS DISTINCT FROM OLD.contract_id
     OR NEW.contract_version IS DISTINCT FROM OLD.contract_version
     OR NEW.sha256 IS DISTINCT FROM OLD.sha256
     OR NEW.data_class IS DISTINCT FROM OLD.data_class
     OR NEW.scope_firma IS DISTINCT FROM OLD.scope_firma
     OR NEW.scope_sektor IS DISTINCT FROM OLD.scope_sektor
     OR NEW.uploaded_by IS DISTINCT FROM OLD.uploaded_by
     OR NEW.uploaded_at IS DISTINCT FROM OLD.uploaded_at THEN
    RAISE EXCEPTION 'sözleşme belgesi değiştirilemez' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER contract_blob_no_update BEFORE UPDATE ON contract_blob
  FOR EACH ROW EXECUTE FUNCTION mdorm_belge_no_update();
CREATE TRIGGER contract_document_no_update BEFORE UPDATE ON contract_document
  FOR EACH ROW EXECUTE FUNCTION mdorm_document_meta_only();
CREATE TRIGGER clause_extract_no_update BEFORE UPDATE ON clause_extract
  FOR EACH ROW EXECUTE FUNCTION mdorm_belge_no_update();
CREATE TRIGGER field_proposal_no_update BEFORE UPDATE ON field_proposal
  FOR EACH ROW EXECUTE FUNCTION mdorm_belge_no_update();
CREATE TRIGGER field_decision_no_update BEFORE UPDATE ON field_decision
  FOR EACH ROW EXECUTE FUNCTION mdorm_belge_no_update();

CREATE TRIGGER contract_blob_no_delete BEFORE DELETE ON contract_blob
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_blob_no_truncate BEFORE TRUNCATE ON contract_blob
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_document_no_delete BEFORE DELETE ON contract_document
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_document_no_truncate BEFORE TRUNCATE ON contract_document
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER clause_extract_no_delete BEFORE DELETE ON clause_extract
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER clause_extract_no_truncate BEFORE TRUNCATE ON clause_extract
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER field_proposal_no_delete BEFORE DELETE ON field_proposal
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER field_proposal_no_truncate BEFORE TRUNCATE ON field_proposal
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER field_decision_no_delete BEFORE DELETE ON field_decision
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER field_decision_no_truncate BEFORE TRUNCATE ON field_decision
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER clm_field_map_no_delete BEFORE DELETE ON clm_field_map
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER clm_field_map_no_truncate BEFORE TRUNCATE ON clm_field_map
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT ON
  contract_blob, contract_document, clause_extract, field_proposal, field_decision
TO mdorm_app;
GRANT SELECT ON clm_field_map TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON
  contract_blob, contract_document, clause_extract, field_proposal, field_decision, clm_field_map
FROM mdorm_app;
GRANT UPDATE (text_layer, page_count, ocr_status) ON contract_document TO mdorm_app;
