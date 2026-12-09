"""CLM sır dosyası ACL kararı SID ile. Linux'ta okuyucu taklit edilir."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mdorm.clm_acl import SID_ADMINISTRATORS, SID_AUTHENTICATED_USERS, SID_EVERYONE, SID_SYSTEM, SID_USERS, acl_is_private, parse_sid_acl, rights_allow_read
from mdorm.clm_gate import ClmServiceGate
from mdorm.clm_taraf import apply_terms, authority_validity
from mdorm.config import get_settings
from mdorm.errors import ConfigError

OWNER = "S-1-5-21-100-200-300-1001"


def _ace(sid: str, *, read: bool = True, allow: bool = True) -> dict:
    return {"sid": sid, "read": read, "allow": allow}


def _reader(owner: str, aces: list[dict]):
    def read(_path: Path):
        return owner, aces

    return read


def _oturum_sahibi() -> str:
    """Windows kapısı gerçek oturum SID'ini verir. Linux'ta okuyucu sahibi varsayar."""
    if os.name != "nt":
        return OWNER
    from mdorm.dosya_acl import _current_user_sid

    return _current_user_sid() or OWNER


def test_sid_herkes_users_ve_yerel_ad_reddedilir(tmp_path: Path):
    sample = "\n".join(
        [
            f"OWNER {OWNER}",
            f"ACE {SID_SYSTEM} Allow FullControl",
            f"ACE {SID_ADMINISTRATORS} Allow FullControl",
            f"ACE {OWNER} Allow ReadAndExecute, Synchronize",
            f"ACE {SID_EVERYONE} Allow Read",
        ]
    )
    owner, aces = parse_sid_acl(sample)
    assert acl_is_private(owner, aces)[0] is False
    for sid in (SID_EVERYONE, SID_USERS, SID_AUTHENTICATED_USERS):
        assert acl_is_private(OWNER, [_ace(OWNER), _ace(sid)])[0] is False
    localized = [
        _ace(OWNER),
        {"sid": "", "name": "Herkes", "read": True, "allow": True},
        {"sid": "", "name": "NT AUTHORITY\\SYSTEM", "read": True, "allow": True},
        {"sid": "", "name": "BUILTIN\\Administrators", "read": True, "allow": True},
    ]
    assert acl_is_private(OWNER, localized)[0] is False
    private = [_ace(OWNER), _ace(SID_SYSTEM), _ace(SID_ADMINISTRATORS), _ace(SID_EVERYONE, allow=False)]
    assert acl_is_private(OWNER, private)[0] is True
    path = tmp_path / "clm.token"
    secret = "sentetik-acl-belirtec"
    path.write_text("token=" + secret + "\nfirma=702\nsektor=04\n", encoding="ascii")
    if os.name == "nt":
        from mdorm.dosya_acl import protect_private

        protect_private(path)
    else:
        path.chmod(0o600)
    oturum = _oturum_sahibi()
    ozel = [_ace(oturum), _ace(SID_SYSTEM), _ace(SID_ADMINISTRATORS), _ace(SID_EVERYONE, allow=False)]
    base = get_settings()
    with pytest.raises(ConfigError) as denied:
        ClmServiceGate(
            base.model_copy(update={"clm_service_token_enabled": True, "clm_service_token_file": str(path)}),
            acl_reader=_reader(oturum, [_ace(oturum), _ace(SID_EVERYONE)]),
        )
    assert secret not in str(denied.value)
    gate = ClmServiceGate(
        base.model_copy(update={"clm_service_token_enabled": True, "clm_service_token_file": str(path)}),
        acl_reader=_reader(oturum, ozel),
    )
    assert gate.enabled is True and secret not in repr(gate)


def test_yonetici_sahip_kullanici_ace_kabul():
    """Yükseltilmiş oturum: sahip Administrators, okuma ACE'si oturum kullanıcısında."""
    user = OWNER
    aces = [_ace(user), _ace(SID_SYSTEM), _ace(SID_ADMINISTRATORS)]
    assert acl_is_private(SID_ADMINISTRATORS, aces, user)[0] is True
    yabanci = aces + [_ace("S-1-5-21-9-9-9-9")]
    assert acl_is_private(SID_ADMINISTRATORS, yabanci, user)[0] is False
    assert acl_is_private(SID_ADMINISTRATORS, aces + [_ace(SID_EVERYONE)], user)[0] is False
    assert acl_is_private(SID_ADMINISTRATORS, [_ace(SID_ADMINISTRATORS), _ace(SID_SYSTEM)], user)[0] is False
    devralinan = [_ace(user), _ace(SID_SYSTEM), {**_ace(SID_ADMINISTRATORS), "inherited": True}]
    assert acl_is_private(SID_ADMINISTRATORS, devralinan, user)[0] is False
    assert acl_is_private("S-1-5-21-1-1-1-2", aces, user)[0] is False


def test_b138_4_yabanci_yazma_reddedilir():
    user = "S-1-5-21-1111-2222-3333-1001"
    other = "S-1-5-21-1111-2222-3333-1002"
    temel = [_ace(user), _ace(SID_SYSTEM), _ace(SID_ADMINISTRATORS)]
    assert acl_is_private(SID_ADMINISTRATORS, temel, user)[0] is True
    for hak in ("Write", "ChangePermissions", "TakeOwnership", "268435456", "1073741824", "Delete"):
        sid = other if hak == "Write" else (SID_USERS if hak == "TakeOwnership" else SID_EVERYONE)
        ek = temel + [{"sid": sid, "allow": True, "read": False, "rights": hak}]
        assert acl_is_private(SID_ADMINISTRATORS, ek, user)[0] is False
    red = temel + [{"sid": other, "allow": False, "read": True, "rights": "Read"}]
    assert acl_is_private(SID_ADMINISTRATORS, red, user)[0] is True


def test_n139_2_kullanici_yalniz_yazma_reddedilir():
    user = "S-1-5-21-1111-2222-3333-1001"
    ortak = [_ace(SID_SYSTEM), _ace(SID_ADMINISTRATORS)]
    yaz = [{"sid": user, "allow": True, "read": False, "rights": "Write"}, *ortak]
    assert acl_is_private(SID_ADMINISTRATORS, yaz, user)[0] is False
    sil = [{"sid": user, "allow": True, "read": False, "rights": "Delete"}, *ortak]
    assert acl_is_private(user, sil, user)[0] is False
    bit = [{"sid": user, "allow": True, "read": False, "rights": "2"}, *ortak]
    assert acl_is_private(SID_ADMINISTRATORS, bit, user)[0] is False


def test_generic_read_sayisi_okuma_sayilir():
    assert rights_allow_read("Allow", "-2147483648") is True
    assert rights_allow_read("Allow", "1179785") is True
    assert rights_allow_read("Allow", "2") is False
    assert rights_allow_read("Deny", "-2147483648") is False
    owner, aces = parse_sid_acl(f"OWNER {OWNER}\nACE {OWNER} Allow -2147483648\nACE {SID_SYSTEM} Allow 1179785\n")
    assert aces[0]["read"] is True and aces[1]["read"] is True
    assert acl_is_private(owner, aces)[0] is True


def test_bos_sozlesme_turu_kapanir():
    ok, reason = apply_terms(
        True,
        None,
        unlimited=False,
        amount_limit=1000,
        currency="TRY",
        contract_type=None,
        tutar=None,
        para_birimi=None,
        sozlesme_turu="CT-01",
    )
    assert ok is False and reason == "SOZLESME_TURU"
    still, still_reason = apply_terms(
        True,
        None,
        unlimited=False,
        amount_limit=1000,
        currency="TRY",
        contract_type="   ",
        tutar=10,
        para_birimi="TRY",
        sozlesme_turu="CT-01",
    )
    assert still is False and still_reason == "SOZLESME_TURU"
    matched, matched_reason = apply_terms(
        True,
        None,
        unlimited=False,
        amount_limit=1000,
        currency="TRY",
        contract_type="CT-01",
        tutar=10,
        para_birimi="TRY",
        sozlesme_turu="CT-01",
    )
    assert matched is True and matched_reason is None


def test_yetki_sunucu_saatine_gore():
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    assert authority_validity(now, now - timedelta(days=1), now + timedelta(days=1), None) == (True, None)
    assert authority_validity(now, now - timedelta(days=2), now - timedelta(days=1), None) == (False, "SURESI_DOLDU")
    assert authority_validity(now, now + timedelta(days=1), now + timedelta(days=2), None) == (False, "HENUZ_BASLAMADI")
    assert authority_validity(now, now - timedelta(days=2), now - timedelta(days=1), now - timedelta(hours=1)) == (False, "IPTAL")
    assert authority_validity(now, now - timedelta(days=1), None, None) == (True, None)
