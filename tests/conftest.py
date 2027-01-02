import os
import subprocess
import tempfile
from pathlib import Path

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"
os.environ["MDORM_DB_NULL_POOL"] = "1"

from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def _retarget_database(url: str, name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, "/" + name, parts.query, parts.fragment))


def ensure_test_urls(root: Path | None = None, environ: dict[str, str] | None = None) -> None:
    env = environ if environ is not None else os.environ
    base = root or ROOT
    if env.get("MDORM_TEST_DATABASE_URL") and env.get("MDORM_TEST_DATABASE_URL_OWNER"):
        return
    env_file = base / "var" / "dev.env"
    if env_file.is_file() and environ is None:
        load_dotenv(env_file)
        if env.get("MDORM_TEST_DATABASE_URL") and env.get("MDORM_TEST_DATABASE_URL_OWNER"):
            return
    install = env.get("MDORM_INSTALL_ROOT") or ""
    secret = Path(install) / "secrets" / "mdorm-dev.env" if install else None
    found: dict[str, str] = {}
    if secret and secret.is_file():
        for line in secret.read_text(encoding="utf-8").splitlines():
            if line.startswith("MDORM_DATABASE_URL_OWNER="):
                found["owner"] = line.split("=", 1)[1].strip()
            elif line.startswith("MDORM_DATABASE_URL="):
                found["app"] = line.split("=", 1)[1].strip()
    if found.get("owner") and found.get("app"):
        env["MDORM_TEST_DATABASE_URL_OWNER"] = _retarget_database(found["owner"], "mdorm_test")
        env["MDORM_TEST_DATABASE_URL"] = _retarget_database(found["app"], "mdorm_test")
        return
    raise RuntimeError("var/dev.env yok ve kurulum sır dosyasından test URL'si türetilemedi. Sahte sır yazılmadı.")


ensure_test_urls()
os.environ["MDORM_DATABASE_URL"] = os.environ["MDORM_TEST_DATABASE_URL"]
os.environ["MDORM_DATABASE_URL_OWNER"] = os.environ["MDORM_TEST_DATABASE_URL_OWNER"]
os.environ["MDORM_ENV"] = "DEV"
os.environ["MDORM_ALLOW_SYNTHETIC_OIDC"] = "1"
os.environ["MDORM_HOST"] = "127.0.0.1"
os.environ["MDORM_PORT"] = "8741"
os.environ["MDORM_BIND_NON_LOOPBACK"] = "0"
os.environ["MDORM_LOGO_WRITE_ENABLED"] = "0"
os.environ["MDORM_EXTERNAL_LIVE_CALLS"] = "0"

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from mdorm.config import get_settings
from tests.utf8_io import prepare_text_kwargs

_subprocess_run = subprocess.run


def _run_utf8(*args, **kwargs):
    return _subprocess_run(*args, **prepare_text_kwargs(args[0] if args else kwargs.get("args"), kwargs))


subprocess.run = _run_utf8


@pytest.fixture(scope="session")
def migrated():
    owner = os.environ.get("MDORM_DATABASE_URL_OWNER") or ""
    name = owner.split("/")[-1].split("?")[0] if owner else ""
    if name != "mdorm_test":
        pytest.skip("Göç URL'si mdorm_test değil. Canlı veritabanına yazılmadı. Atlama geçti sayılmaz.")
    get_settings.cache_clear()
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    engine = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    grant = (ROOT / "deploy" / "sql" / "02_grant_app.sql").read_text(encoding="utf-8")
    begin = grant.index("-- MDORM_GRANT_BODY_BEGIN")
    end = grant.index("-- MDORM_GRANT_BODY_END")
    body = grant[begin:end].split("\n", 1)[1]
    with engine.begin() as conn:
        current = conn.execute(text("SELECT current_database()")).scalar()
        if current != "mdorm_test":
            raise RuntimeError("Test yetkisi yalnız mdorm_test içindir. Kaynak veya kopya yazılmadı.")
        conn.execute(text("DO $mdorm_test_grant$\nDECLARE\n  rel regclass;\nBEGIN\n" + body + "\nEND\n$mdorm_test_grant$;"))
    yield engine


@pytest.fixture
def clean(migrated):
    with migrated.begin() as conn:
        conn.execute(text("SELECT set_config('application_name', 'mdorm-maintenance', true)"))
        conn.execute(text("SELECT set_config('mdorm.allow_truncate', 'on', true)"))
        conn.execute(
            text(
                """
                TRUNCATE
                  dis_dogrulama, party_tur_duzeltme, party_kyb_aday, party_altin_isaret, urun_teknik, maliyet_tasarim, party_risk, kisi_kurum_bag_olay, kisi_kurum_bag, party_kimlik_dogrulama, party_sicil_serh, party_sicil_sube, party_sicil_kisi, party_sicil, sicil_butce_gun,
                  uretim_firma_bag, aktarim_kod, aktarim_satir, aktarim_parti,
                  nexus_soy, nexus_satir, nexus_parti,
                  olay_teslim, izleme_kvkk_dayanak,
                  altin_yasam_iz, izleme_uyari, izleme_anlik, izleme_kaynak, dogrulama_istek,
                  steward_eslesme, sirket_kodu, olay_durum_iz, olay_kutu, olay_uc, istisna_kural, altin_yasam,
                  altin_sozlesme, altin_aday_karar, altin_aday,
                  apivom_representation_proposal, apivom_gazette, apivom_bankruptcy, apivom_branch,
                  apivom_capital, apivom_address, apivom_nace, apivom_evidence, apivom_budget_hold, apivom_budget_day,
                  login_audit, app_session, app_parola_zarf, app_user_scope, app_user,
                  payroll_reference, rotation_record, training_record, hr_employee, training_catalog, hr_position,
                  reporting_node, shared_service, fixed_asset, product_lifecycle, routing_operation, routing_header,
                  bom_line, bom_header,
                  brand_link, quality_standard, customs_file, logistics_service, price_node, cost_snapshot,
                  cash_position, collection_channel, bank_master,
                  contract_template_clause, contract_collateral_link, contract_obligation, contract_critical_date,
                  kvkk_processor_agreement, kvkk_verbis, authority_document, license_permit,
                  legal_dispute, intellectual_property, contract_template, finance_instrument,
                  field_decision, field_proposal, clause_extract, contract_document, contract_blob,
                  signature_snapshot, contract_material_line, verification_observation, integration_message,
                  representation_cancel, representation_member, representation_authority, material_source_code,
                  contract_type_clause, clause_library, contract_type,
                  example_parameter,
                  gtin_assignment, gtin_prefix, dsar_request, logo_fixture, logo_field_map,
                  approval_chain_row, approval_chain_table, external_fixture,
                  quality_issue, quality_score_record, access_audit, destruction_certificate,
                  legal_hold, retention_rule, field_card, org_succession, product_hazard, product_category,
                  customer_pack_spec, logo_org_map, category,
                  contract_clause, contract_card, grup_sirket, olcum_kaydi, sku, packaging, product, org_unit, location,
                  merge_record, consumer_inbox, dead_letter, configurable_value,
                  rule_test_case, rule_simulation, rule_effect, rule_version, ruleset_release,
                  approval_task, change_request, bank_account, party_company_link, party_role,
                  party_identifier, party, rule_definition, outbox_event, idempotency_record,
                  entity_version, decision_trace, audit_log
                """
            )
        )
        conn.execute(
            text(
                """
                TRUNCATE oznitelik_karar_kaydi, oznitelik_deger, oznitelik_tanimi, alan_karti,
                         kural_ailesi, olay_katalogu, kci_kimlik, katalog_bosluk
                """
            )
        )
        from mdorm.katalog import yukle

        yukle(conn)
    yield migrated


@pytest.fixture
def app(clean):
    get_settings.cache_clear()
    from mdorm.grants import bilet_dosyaya, bilet_kur_sahip, bilet_uret

    bilet = bilet_uret()
    kok = Path(tempfile.mkdtemp(prefix=f"mdorm-bilet-{os.getpid()}-"))
    dosya = kok / "karar.bilet"
    bilet_dosyaya(dosya, bilet)
    os.environ["MDORM_KARAR_BILET_DOSYA"] = str(dosya)
    os.environ.pop("MDORM_KARAR_BILET", None)
    bilet_kur_sahip(os.environ["MDORM_DATABASE_URL_OWNER"], bilet)
    from mdorm.main import create_app

    application = create_app()
    try:
        yield application
    finally:
        application.state.engine.dispose()


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client
