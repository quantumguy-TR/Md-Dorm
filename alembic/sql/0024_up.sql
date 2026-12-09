-- 0.1.78 ile 0023'te kalmış veritabanı tetik ve yetkiyi burada alır.
-- 0022 zaten uyguladıysa DROP IF EXISTS sonrası aynı koruma yeniden kurulur.

DROP TRIGGER IF EXISTS apivom_evidence_no_update ON apivom_evidence;
DROP TRIGGER IF EXISTS apivom_evidence_no_delete ON apivom_evidence;
DROP TRIGGER IF EXISTS apivom_evidence_no_truncate ON apivom_evidence;
DROP TRIGGER IF EXISTS apivom_gazette_no_update ON apivom_gazette;
DROP TRIGGER IF EXISTS apivom_gazette_no_delete ON apivom_gazette;
DROP TRIGGER IF EXISTS apivom_gazette_no_truncate ON apivom_gazette;
DROP TRIGGER IF EXISTS apivom_nace_no_delete ON apivom_nace;
DROP TRIGGER IF EXISTS apivom_nace_no_truncate ON apivom_nace;
DROP TRIGGER IF EXISTS apivom_address_no_delete ON apivom_address;
DROP TRIGGER IF EXISTS apivom_address_no_truncate ON apivom_address;
DROP TRIGGER IF EXISTS apivom_capital_no_delete ON apivom_capital;
DROP TRIGGER IF EXISTS apivom_capital_no_truncate ON apivom_capital;
DROP TRIGGER IF EXISTS apivom_branch_no_delete ON apivom_branch;
DROP TRIGGER IF EXISTS apivom_branch_no_truncate ON apivom_branch;
DROP TRIGGER IF EXISTS apivom_bankruptcy_no_delete ON apivom_bankruptcy;
DROP TRIGGER IF EXISTS apivom_bankruptcy_no_truncate ON apivom_bankruptcy;
DROP TRIGGER IF EXISTS apivom_representation_proposal_no_delete ON apivom_representation_proposal;
DROP TRIGGER IF EXISTS apivom_representation_proposal_no_truncate ON apivom_representation_proposal;
DROP TRIGGER IF EXISTS apivom_budget_day_no_delete ON apivom_budget_day;
DROP TRIGGER IF EXISTS apivom_budget_day_no_truncate ON apivom_budget_day;

CREATE TRIGGER apivom_evidence_no_update BEFORE UPDATE ON apivom_evidence FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_evidence_no_delete BEFORE DELETE ON apivom_evidence FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_evidence_no_truncate BEFORE TRUNCATE ON apivom_evidence FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_gazette_no_update BEFORE UPDATE ON apivom_gazette FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_gazette_no_delete BEFORE DELETE ON apivom_gazette FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_gazette_no_truncate BEFORE TRUNCATE ON apivom_gazette FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_nace_no_delete BEFORE DELETE ON apivom_nace FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_nace_no_truncate BEFORE TRUNCATE ON apivom_nace FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_address_no_delete BEFORE DELETE ON apivom_address FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_address_no_truncate BEFORE TRUNCATE ON apivom_address FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_capital_no_delete BEFORE DELETE ON apivom_capital FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_capital_no_truncate BEFORE TRUNCATE ON apivom_capital FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_branch_no_delete BEFORE DELETE ON apivom_branch FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_branch_no_truncate BEFORE TRUNCATE ON apivom_branch FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_bankruptcy_no_delete BEFORE DELETE ON apivom_bankruptcy FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_bankruptcy_no_truncate BEFORE TRUNCATE ON apivom_bankruptcy FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_representation_proposal_no_delete BEFORE DELETE ON apivom_representation_proposal FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_representation_proposal_no_truncate BEFORE TRUNCATE ON apivom_representation_proposal FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_budget_day_no_delete BEFORE DELETE ON apivom_budget_day FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_budget_day_no_truncate BEFORE TRUNCATE ON apivom_budget_day FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT ON apivom_evidence, apivom_gazette TO mdorm_app;
GRANT SELECT, INSERT, UPDATE ON
  apivom_nace, apivom_address, apivom_capital, apivom_branch,
  apivom_bankruptcy, apivom_representation_proposal, apivom_budget_day
TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON apivom_evidence, apivom_gazette FROM mdorm_app;
REVOKE DELETE, TRUNCATE ON
  apivom_nace, apivom_address, apivom_capital, apivom_branch,
  apivom_bankruptcy, apivom_representation_proposal, apivom_budget_day
FROM mdorm_app;
