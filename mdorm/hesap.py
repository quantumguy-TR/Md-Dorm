"""MDM yerel kullanıcı ve oturum. Entra bağlanmaz."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from sqlalchemy import text
from sqlalchemy.orm import Session

from ulid import ULID

from mdorm.errors import MdormError
from mdorm.security import Principal

AYRIK = frozenset({"veri_yonetimi", "kvkk", "onaylayici", "kural_onay"})


def teslim_dogrula(session: Session, teslim: str, acan: str) -> str:
    if not teslim or teslim == acan:
        raise MdormError("GOREV", "Ayrıcalıklı hesabın parolası açan kişiye verilmez.", 422)
    row = session.execute(
        text("SELECT id, roles, active FROM app_user WHERE id = :id"),
        {"id": teslim},
    ).one_or_none()
    if row is None or not row.active or not ({"VERI_YONETIMI", "KVKK_SORUMLUSU"} & set(row.roles)):
        raise MdormError("GOREV", "Teslim alan Veri Yönetimi veya KVKK olmalıdır.", 422)
    return row.id


def zarf_koy(session: Session, actor: Principal, user_id: str, teslim: str, password: str) -> str:
    from mdorm.altin_aday import _istek

    _istek(session, actor)
    try:
        return session.execute(
            text("SELECT mdorm_parola_koy(:user, :teslim, :gizli)"),
            {"user": user_id, "teslim": teslim, "gizli": password},
        ).scalar()
    except Exception as exc:
        mesaj = str(getattr(exc, "orig", exc))
        if "gorev ayriligi" in mesaj:
            raise MdormError("GOREV", "Teslim alan Veri Yönetimi veya KVKK olmalıdır.", 422) from exc
        raise


ROLES = {
    "yazar": (["VERI_SORUMLUSU"], "POZ-MDM-UZMAN-01"),
    "onaylayici": (["ANA_VERI_BIRIMI"], "POZ-MDM-KONTROL-01"),
    "is_okuma": (["IC_DENETIM"], "POZ-DENETIM-01"),
    "bt": (["BT_YONETICISI"], "POZ-BT-01"),
    "veri_yonetimi": (["VERI_YONETIMI"], "POZ-VERI-YON-01"),
    "kvkk": (["KVKK_SORUMLUSU"], "POZ-KVKK-01"),
    "kural_yazar": (["KURAL_SAHIBI"], "POZ-KURAL-YAZAR-01"),
    "kural_onay": (["BAGIMSIZ_GOZDEN_GECIREN"], "POZ-KURAL-ONAY-01"),
    "risk_satinalma": (["RISK_SATINALMA"], "POZ-RISK-SATINALMA-01"),
    "risk_finans": (["RISK_FINANS"], "POZ-RISK-FINANS-01"),
    "hukuk": (["HUKUK"], "POZ-HUKUK-01"),
}
LOCK_AFTER = 5
LOCK_MINUTES = 15
SESSION_HOURS = 8
GIRIS_MESAJ = "Kullanıcı veya parola hatalı."
_DUMMY_HASH = bcrypt.hashpw(b"mdorm-zaman-esitle", bcrypt.gensalt()).decode("ascii")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def check_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("ascii"))
    except ValueError:
        return False


def random_password() -> str:
    return secrets.token_urlsafe(18)


def _new() -> str:
    return str(ULID())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(session: Session, username: str, action: str, ip: str, hedef: str | None = None) -> None:
    session.execute(
        text("INSERT INTO login_audit (id, username, action, at, ip, hedef) VALUES (:id, :u, :a, :at, :ip, :h)"),
        {"id": _new(), "u": username, "a": action, "at": _now(), "ip": ip or "yerel", "h": hedef},
    )


def create_user(
    session: Session,
    username: str,
    password: str,
    role: str,
    *,
    must_change: bool,
    acan: str = "yerel-komut",
    ip: str = "yerel",
) -> str:
    """Hesap açar. Açan ve açılan hesap oturum denetim izine HESAP satırıyla düşer; aynı işlemde yazılır."""
    key = role.strip().lower()
    if key not in ROLES:
        raise MdormError("ROL", "Rol yazar, onaylayici, is_okuma, bt, veri_yonetimi, kvkk, kural_yazar, kural_onay, risk_satinalma, risk_finans veya hukuk olmalıdır.", 422)
    name = username.strip().lower()
    if not name or len(password) < 12:
        raise MdormError("SIFRE", "Kullanıcı adı ve en az 12 karakterlik parola gerekir.", 422)
    roles, position = ROLES[key]
    user_id = _new()
    from mdorm.config import get_settings

    if get_settings().karar_bilet:
        from mdorm.altin_aday import _istek

        _istek(session, Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ()))
    session.execute(
        text("SELECT mdorm_kullanici_ac(:id, :u, :h, :role, :pos, :must)"),
        {
            "id": user_id,
            "u": name,
            "h": hash_password(password),
            "role": roles[0],
            "pos": position,
            "must": must_change,
        },
    )
    _audit(session, acan, "HESAP", ip, name)
    return user_id


def load_scope_rows(session: Session, user_id: str):
    return session.execute(
        text(
            """
            SELECT id, sektor, firma FROM app_user_scope
            WHERE user_id = :id AND active
            ORDER BY created_at, id
            """
        ),
        {"id": user_id},
    ).all()


def load_pairs(session: Session, user_id: str) -> tuple[tuple[str, str], ...]:
    return tuple((row.sektor, row.firma) for row in load_scope_rows(session, user_id))


def _axes(pairs: tuple[tuple[str, str], ...]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if any(sektor == "tum" and firma == "tum" for sektor, firma in pairs):
        return ("tum",), ("tum",)
    return tuple(dict.fromkeys(sektor for sektor, _firma in pairs)), tuple(dict.fromkeys(firma for _sektor, firma in pairs))


def _principal(row, csrf: str = "", pairs: tuple[tuple[str, str], ...] = ()) -> Principal:
    sektor, firma = _axes(pairs)
    return Principal(
        sub=row.user_id if hasattr(row, "user_id") else row.id,
        position_code=row.position_code,
        position_title=row.username,
        roles=tuple(row.roles),
        sektor=sektor,
        firma=firma,
        csrf=csrf,
        must_change=bool(row.must_change_password),
        kapsam=pairs,
    )


def login(session: Session, username: str, password: str, ip: str) -> tuple[Principal, str, str]:
    name = username.strip().lower()
    row = session.execute(text("SELECT * FROM app_user WHERE username = :u"), {"u": name}).first()
    if row is None or not row.active:
        check_password(password, _DUMMY_HASH if row is None else row.password_hash)
        _audit(session, name, "BASARISIZ", ip)
        session.commit()
        raise MdormError("GIRIS", GIRIS_MESAJ, 401)
    if row.locked_until is not None and row.locked_until > _now():
        check_password(password, row.password_hash)
        _audit(session, name, "KILIT", ip)
        session.commit()
        raise MdormError("GIRIS", GIRIS_MESAJ, 401)
    if not check_password(password, row.password_hash):
        failed = int(row.failed_count) + 1
        locked = _now() + timedelta(minutes=LOCK_MINUTES) if failed >= LOCK_AFTER else None
        session.execute(text("SELECT mdorm_giris_basarisiz(:id)"), {"id": row.id})
        _audit(session, name, "KILIT" if locked else "BASARISIZ", ip)
        session.commit()
        raise MdormError("GIRIS", GIRIS_MESAJ, 401)
    session.execute(
        text("SELECT mdorm_giris_basarili(:id)"),
        {"id": row.id},
    )
    session_id = _new()
    csrf = secrets.token_urlsafe(24)
    session.execute(
        text(
            """
            INSERT INTO app_session (id, user_id, csrf, created_at, expires_at)
            VALUES (:id, :uid, :csrf, :at, :exp)
            """
        ),
        {
            "id": session_id,
            "uid": row.id,
            "csrf": csrf,
            "at": _now(),
            "exp": _now() + timedelta(hours=SESSION_HOURS),
        },
    )
    _audit(session, name, "GIRIS", ip)
    session.commit()
    fresh = session.execute(text("SELECT * FROM app_user WHERE id = :id"), {"id": row.id}).one()
    principal = _principal(fresh, csrf, load_pairs(session, fresh.id))
    return principal, session_id, csrf


def session_principal(session: Session, session_id: str) -> Principal | None:
    row = session.execute(
        text(
            """
            SELECT s.id AS session_id, s.csrf, s.expires_at, s.revoked_at,
                   u.id AS user_id, u.username, u.roles, u.position_code,
                   u.active, u.must_change_password
            FROM app_session s
            JOIN app_user u ON u.id = s.user_id
            WHERE s.id = :id
            """
        ),
        {"id": session_id},
    ).first()
    if row is None or row.revoked_at is not None or not row.active or row.expires_at <= _now():
        return None
    return _principal(row, row.csrf, load_pairs(session, row.user_id))


def logout(session: Session, session_id: str, ip: str) -> None:
    row = session.execute(
        text(
            """
            SELECT u.username FROM app_session s JOIN app_user u ON u.id = s.user_id WHERE s.id = :id
            """
        ),
        {"id": session_id},
    ).first()
    session.execute(
        text("UPDATE app_session SET revoked_at = :at WHERE id = :id AND revoked_at IS NULL"),
        {"at": _now(), "id": session_id},
    )
    if row is not None:
        _audit(session, row.username, "CIKIS", ip)
    session.commit()


def _revoke_sessions(session: Session, user_id: str, keep: str = "") -> None:
    session.execute(
        text(
            """
            UPDATE app_session
            SET revoked_at = :at
            WHERE user_id = :id AND revoked_at IS NULL AND id <> :keep
            """
        ),
        {"at": _now(), "id": user_id, "keep": keep},
    )


def _yetki(session: Session, username: str, ip: str, mesaj: str) -> None:
    _audit(session, username, "YETKI", ip)
    session.commit()
    raise MdormError("YETKI", mesaj, 403)


def change_password(session: Session, user_id: str, password: str, ip: str, keep_session: str = "") -> None:
    row = session.execute(
        text("SELECT id, username, password_hash, roles, position_code FROM app_user WHERE id = :id"),
        {"id": user_id},
    ).one_or_none()
    if row is None:
        raise MdormError("KAYIT_YOK", "Kullanıcı yok.", 404)
    if len(password) < 12:
        raise MdormError("SIFRE", "Parola en az 12 karakter olmalıdır.", 422)
    if check_password(password, row.password_hash):
        raise MdormError("SIFRE", "Yeni parola eskisiyle aynı olamaz.", 422)
    from mdorm.altin_aday import _istek

    _istek(session, Principal(row.id, row.position_code, row.username, tuple(row.roles), (), ()))
    session.execute(
        text("SELECT mdorm_sifre_yaz(:id, :h, false)"),
        {"h": hash_password(password), "id": user_id},
    )
    _revoke_sessions(session, user_id, keep_session)
    _audit(session, row.username, "SIFRE", ip)
    session.commit()


def rol_ver(session: Session, actor: Principal, user_id: str, role: str, ip: str, teslim: str | None = None) -> dict:
    key = str(role or "").strip().lower()
    if key in AYRIK:
        alan = teslim_dogrula(session, str(teslim or "").strip(), actor.sub)
        set_role(session, actor, user_id, key, ip, commit=False)
        password = reset_password(session, user_id, ip, actor, commit=False)
        zarf = zarf_koy(session, actor, user_id, alan, password)
        session.commit()
        return {"id": user_id, "rol": key, "zarf_id": zarf, "teslim_alan": alan}
    set_role(session, actor, user_id, key, ip)
    return {"id": user_id, "rol": key}


def set_role(session: Session, actor: Principal, user_id: str, role: str, ip: str, *, commit: bool = True) -> None:
    key = role.strip().lower()
    if key not in ROLES:
        raise MdormError("ROL", "Rol yazar, onaylayici, is_okuma, bt, veri_yonetimi, kvkk, kural_yazar, kural_onay, risk_satinalma, risk_finans veya hukuk olmalıdır.", 422)
    actor_name = actor.position_title or actor.sub
    if not actor.has("BT_YONETICISI"):
        _yetki(session, actor_name, ip, "Rolü yalnız BT yöneticisi verir.")
    if actor.sub == user_id:
        _yetki(session, actor_name, ip, "Yönetici kendi rolünü değiştiremez.")
    target = session.execute(text("SELECT roles FROM app_user WHERE id = :id"), {"id": user_id}).one_or_none()
    if target is None:
        raise MdormError("KAYIT_YOK", "Kullanıcı yok.", 404)
    if "BT_YONETICISI" in list(target.roles):
        _yetki(session, actor_name, ip, "Akran BT yöneticisinin rolü değişmez.")
    if key == "bt":
        _yetki(session, actor_name, ip, "BT yöneticisi başka BT yöneticisi açamaz.")
    roles, position = ROLES[key]
    from mdorm.altin_aday import _istek

    _istek(session, actor)
    result = session.execute(
        text("SELECT mdorm_kullanici_rol(:id, :role, :pos)"),
        {"role": roles[0], "pos": position, "id": user_id},
    )
    if result.rowcount != 1:
        raise MdormError("KAYIT_YOK", "Kullanıcı yok.", 404)
    _audit(session, actor_name, "YETKI", ip)
    if commit:
        session.commit()


def set_active(session: Session, user_id: str, active: bool, actor: Principal | None = None) -> None:
    if actor is not None:
        from mdorm.altin_aday import _istek

        _istek(session, actor)
    try:
        session.execute(
            text("SELECT mdorm_kullanici_durum(:id, :a)"),
            {"a": active, "id": user_id},
        )
    except Exception as exc:
        mesaj = str(getattr(exc, "orig", exc))
        if "onayci yok" in mesaj:
            raise MdormError("KAYIT_YOK", "Kullanıcı yok.", 404) from exc
        raise
    if not active:
        session.execute(
            text("UPDATE app_session SET revoked_at = :at WHERE user_id = :id AND revoked_at IS NULL"),
            {"at": _now(), "id": user_id},
        )
    session.commit()


_ONCE: dict[str, str] = {}


def issue_secret(password: str) -> str:
    ticket = _new()
    _ONCE[ticket] = password
    return ticket


def take_secret(ticket: str) -> str | None:
    return _ONCE.pop(str(ticket or ""), None)


def reset_password(session: Session, user_id: str, ip: str = "yerel", actor: Principal | None = None, *, commit: bool = True) -> str:
    password = random_password()
    if actor is not None:
        from mdorm.altin_aday import _istek

        _istek(session, actor)
    result = session.execute(
        text("SELECT mdorm_sifre_yaz(:id, :h, true)"),
        {"h": hash_password(password), "id": user_id},
    )
    if result.rowcount != 1:
        raise MdormError("KAYIT_YOK", "Kullanıcı yok.", 404)
    _revoke_sessions(session, user_id)
    row = session.execute(text("SELECT username FROM app_user WHERE id = :id"), {"id": user_id}).one()
    _audit(session, row.username, "SIFRE", ip)
    if commit:
        session.commit()
    return password


def grant_role_allowed(actor: Principal, role: str, target_id: str, session: Session, ip: str) -> None:
    key = role.strip().lower()
    actor_name = actor.position_title or actor.sub
    if not actor.has("BT_YONETICISI"):
        _yetki(session, actor_name, ip, "Kullanıcıyı yalnız BT yöneticisi açar.")
    if key == "bt":
        _yetki(session, actor_name, ip, "BT yöneticisi başka BT yöneticisi açamaz.")
    if actor.sub == target_id:
        _yetki(session, actor_name, ip, "Yönetici kendi rolünü değiştiremez.")


def scope_pair(sektor: str, firma: str) -> tuple[str, str]:
    sector = str(sektor or "").strip()
    firm = str(firma or "").strip()
    if not sector or not firm:
        raise MdormError("KAPSAM", "Sektör ve firma birlikte verilir.", 422)
    if (sector == "tum") != (firm == "tum"):
        raise MdormError("KAPSAM", "Tüm kiracılar yalnız tum/tum olarak açılır.", 422)
    if len(sector) > 40 or len(firm) > 40:
        raise MdormError("KAPSAM", "Sektör veya firma çok uzun.", 422)
    return sector, firm


def assign_scope(session: Session, actor: Principal, user_id: str, sektor: str, firma: str, ip: str) -> str:
    actor_name = actor.position_title or actor.sub
    if not actor.has("BT_YONETICISI"):
        _yetki(session, actor_name, ip, "Kapsamı yalnız BT yöneticisi verir.")
    if actor.sub == user_id:
        _audit(session, actor_name, "KAPSAM", ip)
        session.commit()
        raise MdormError("KAPSAM", "Yönetici kendine kapsam veremez.", 403)
    sector, firm = scope_pair(sektor, firma)
    owner = session.execute(text("SELECT id, roles FROM app_user WHERE id = :id"), {"id": user_id}).one_or_none()
    if owner is None:
        raise MdormError("KAYIT_YOK", "Kullanıcı yok.", 404)
    if "BT_YONETICISI" in list(owner.roles):
        _audit(session, actor_name, "KAPSAM", ip)
        session.commit()
        raise MdormError("KAPSAM", "BT yöneticisi iş verisi görmez. Kapsam verilmez.", 403)
    existing = session.execute(
        text("SELECT id, active FROM app_user_scope WHERE user_id = :id AND sektor = :s AND firma = :f"),
        {"id": user_id, "s": sector, "f": firm},
    ).first()
    if existing is None:
        scope_id = _new()
        session.execute(
            text(
                """
                INSERT INTO app_user_scope (id, user_id, sektor, firma, active, created_at)
                VALUES (:id, :uid, :s, :f, true, :at)
                """
            ),
            {"id": scope_id, "uid": user_id, "s": sector, "f": firm, "at": _now()},
        )
    else:
        scope_id = existing.id
        session.execute(
            text("UPDATE app_user_scope SET active = true, retired_at = NULL WHERE id = :id"),
            {"id": scope_id},
        )
    _audit(session, actor_name, "KAPSAM", ip)
    session.commit()
    return scope_id


def retire_scope(session: Session, actor: Principal, scope_id: str, ip: str) -> None:
    actor_name = actor.position_title or actor.sub
    if not actor.has("BT_YONETICISI"):
        _yetki(session, actor_name, ip, "Kapsamı yalnız BT yöneticisi kapatır.")
    row = session.execute(
        text("SELECT id, user_id FROM app_user_scope WHERE id = :id AND active"),
        {"id": scope_id},
    ).first()
    if row is None:
        raise MdormError("KAYIT_YOK", "Kapsam yok.", 404)
    if actor.sub == row.user_id:
        _audit(session, actor_name, "KAPSAM", ip)
        session.commit()
        raise MdormError("KAPSAM", "Yönetici kendine kapsam veremez.", 403)
    session.execute(
        text("UPDATE app_user_scope SET active = false, retired_at = :at WHERE id = :id"),
        {"at": _now(), "id": scope_id},
    )
    _audit(session, actor_name, "KAPSAM", ip)
    session.commit()


def list_users(session: Session) -> list[dict]:
    rows = session.execute(
        text(
            """
            SELECT id, username, roles, position_code, active, must_change_password
            FROM app_user ORDER BY username
            """
        )
    ).all()
    found = []
    for row in rows:
        pairs = load_scope_rows(session, row.id)
        found.append(
            {
                "id": row.id,
                "username": row.username,
                "roles": list(row.roles),
                "position_code": row.position_code,
                "active": row.active,
                "must_change_password": row.must_change_password,
                "kapsam": [{"id": item.id, "sektor": item.sektor, "firma": item.firma} for item in pairs],
            }
        )
    return found
