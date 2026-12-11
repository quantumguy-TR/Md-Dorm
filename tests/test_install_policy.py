"""Seçilen çalışma alanı, kapsama, çakışma ve üzerine yazma. MDM kurulum ilkesi."""

import pytest

from mdorm.install_policy import PolicyError, decide_install_layout, decide_remove
from mdorm.pg_artifact import EDB_PG16_SHA256, sha256_matches

WORK = r"C:\Operator"
STAGING = r"C:\Operator\MDORM-0.1.1-dev"
INSTALL = r"C:\Operator\MDORM-DEV"
EXISTING = {WORK, STAGING}


@pytest.fixture(autouse=True)
def _sahte_profil(monkeypatch):
    # W-145-1: Windows'ta USERPROFILE hep doludur ve ilke onu yeğler; test kendi sahte kökünü profil yapar.
    monkeypatch.setenv("USERPROFILE", WORK)
    monkeypatch.setenv("HOME", WORK)


def _ok(**overrides):
    values = dict(
        workspace=WORK,
        staging=STAGING,
        install_root=INSTALL,
        port=8741,
        listening_ports=set(),
        explicit_workspace=True,
        existing_paths=set(EXISTING),
        reparse_paths=set(),
    )
    values.update(overrides)
    return decide_install_layout(**values)


def test_yetkili_calisma_alani_kabul():
    report = _ok()
    assert report["install_root"] == INSTALL
    assert report["uygun"] is True


def test_varsayilan_sahne_cocugu_kabul():
    stage = r"C:\Operator\MDORM-STAGE"
    report = decide_install_layout(
        workspace=stage,
        staging=stage + r"\MDORM-0.1.1-dev",
        install_root=stage + r"\MDORM-DEV",
        port=8741,
        explicit_workspace=False,
        existing_paths={stage, stage + r"\MDORM-0.1.1-dev"},
        reparse_paths=set(),
    )
    assert report["workspace"] == stage


def test_temp_ve_surucu_kok_mdorm_red():
    with pytest.raises(PolicyError) as denied_temp:
        _ok(staging=r"C:\TEMP\MDORM-0.1.1-dev")
    assert denied_temp.value.kod == "TEMP_YASAK"
    with pytest.raises(PolicyError) as explicit_temp:
        decide_install_layout(
            workspace=r"C:\TEMP",
            staging=r"C:\TEMP\paket",
            install_root=r"C:\TEMP\MDORM-DEV",
            port=8741,
            explicit_workspace=True,
            existing_paths={r"C:\TEMP", r"C:\TEMP\paket"},
            reparse_paths=set(),
        )
    assert explicit_temp.value.kod == "TEMP_YASAK"
    with pytest.raises(PolicyError) as nested_temp:
        decide_install_layout(
            workspace=r"C:\TEMP\alt",
            staging=r"C:\TEMP\alt\paket",
            install_root=r"C:\TEMP\alt\MDORM-DEV",
            port=8741,
            explicit_workspace=True,
            existing_paths={r"C:\TEMP\alt", r"C:\TEMP\alt\paket"},
            reparse_paths=set(),
        )
    assert nested_temp.value.kod == "TEMP_YASAK"
    with pytest.raises(PolicyError) as outside:
        _ok(
            workspace=r"C:\Baska",
            staging=r"C:\Baska\paket",
            install_root=r"C:\Baska\MDORM-DEV",
            existing_paths={r"C:\Baska", r"C:\Baska\paket"},
        )
    assert outside.value.kod == "PROFIL_DISI"
    with pytest.raises(PolicyError) as denied_root:
        _ok(install_root=r"C:\MDORM-DEV")
    assert denied_root.value.kod == "KURULUM_COCUGU"


def test_traversal_ve_hassas_yol_red():
    with pytest.raises(PolicyError):
        _ok(install_root=WORK + r"\..\MDORM-DEV")
    with pytest.raises(PolicyError) as sensitive:
        _ok(workspace=r"C:\Windows", staging=r"C:\Windows\paket", install_root=r"C:\Windows\MDORM-DEV")
    assert sensitive.value.kod == "CALISMA_ALANI_YASAK"


def test_reparse_ve_uzerine_yazma_red():
    with pytest.raises(PolicyError) as reparse:
        _ok(reparse_paths={INSTALL})
    assert reparse.value.kod == "REPARSE"
    with pytest.raises(PolicyError) as exists:
        _ok(existing_paths=set(EXISTING) | {INSTALL})
    assert exists.value.kod == "UZERINE_YAZMA"


def test_dolu_ve_korumali_port_red():
    for port, kod in ((8000, "PORT_YASAK"), (8800, "PORT_YASAK"), (80, "PORT_YASAK"), (443, "PORT_YASAK")):
        with pytest.raises(PolicyError) as denied:
            _ok(port=port)
        assert denied.value.kod == kod
    with pytest.raises(PolicyError) as busy:
        _ok(port=54321, listening_ports={54321})
    assert busy.value.kod == "PORT_DOLU"


def test_ic_ice_kok_red():
    with pytest.raises(PolicyError) as nested:
        _ok(staging=INSTALL + r"\paket")
    assert nested.value.kod in {"SAHNE_DISI", "KOK_IC_ICE", "KURULUM_COCUGU"}


def test_kaldirma_yalniz_cocuk():
    report = decide_remove(
        workspace=WORK,
        install_root=INSTALL,
        explicit_workspace=True,
        existing_paths={WORK, INSTALL},
        reparse_paths=set(),
    )
    assert report["uygun"] is True
    with pytest.raises(PolicyError):
        decide_remove(
            workspace=WORK,
            install_root=r"C:\MDORM-DEV",
            explicit_workspace=True,
            existing_paths={WORK, r"C:\MDORM-DEV"},
            reparse_paths=set(),
        )


def test_pg_ozeti_sabit():
    assert sha256_matches(EDB_PG16_SHA256.upper())
    assert not sha256_matches("0" * 64)
