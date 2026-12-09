"""Windows charmap `ı` yazamaz. Alt süreç UTF-8 kullanır."""

from tests.test_split_root import _copy_unlocked, _sandbox_ignore
from tests.utf8_io import prepare_text_kwargs


def test_alt_surec_utf8_ve_psql_istemci(monkeypatch):
    monkeypatch.setenv("PYTHONUTF8", "")
    prepared = prepare_text_kwargs(["psql", "-c", "SELECT 1"], {"text": True, "input": "Yalnız"})
    assert prepared["encoding"] == "utf-8"
    assert prepared["env"]["PYTHONIOENCODING"] == "utf-8"
    assert prepared["env"]["PYTHONUTF8"] == "1"
    assert prepared["env"]["PGCLIENTENCODING"] == "UTF8"
    assert "ı" in prepared["input"]
    other = prepare_text_kwargs(["python", "-c", "pass"], {"text": True, "env": {"PATH": "x"}})
    assert "PGCLIENTENCODING" not in other["env"]
    assert other["env"]["PATH"] == "x"


def test_sandbox_kopyasi_laboratuvar_ve_gunlugu_almaz(tmp_path):
    ignored = _sandbox_ignore()(str(tmp_path), ["lab", "mdorm", "rabbit.log", "README.md"])
    assert "lab" in ignored
    assert "rabbit.log" in ignored
    assert "mdorm" not in ignored
    assert "README.md" not in ignored


def test_kilitli_dosya_kopyayi_bozmaz(monkeypatch, tmp_path):
    import shutil

    def locked(*_args, **_kwargs):
        err = PermissionError("locked")
        err.winerror = 32
        raise err

    monkeypatch.setattr(shutil, "copy2", locked)
    _copy_unlocked(tmp_path / "kaynak", tmp_path / "hedef")
