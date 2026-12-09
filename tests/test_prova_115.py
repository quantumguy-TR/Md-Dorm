"""Klon prova canlı sır dizinine yazmaz."""

from __future__ import annotations

from tests.test_geri_085 import WIN


def test_klon_bilet_gecici_dizinde():
    goc = (WIN / "Goc-MDORM.ps1").read_text(encoding="utf-8-sig")
    prova = (WIN / "Prova-Yerinde.ps1").read_text(encoding="utf-8-sig")
    assert 'if ($Mod -eq "klon")' in goc
    assert "mdorm-klon-" in goc
    assert goc.index("Get-MdrmSirOzet") < goc.index("bilet_dosyaya")
    assert "Canli sir dizini klon sirasinda degisti" in goc
    assert "Canli sir dizini prova sirasinda degisti" in prova
    assert prova.index("Prova dosyasi yazilmadi") < prova.index("prova-kaydet")
    assert prova.index("Get-MdrmSirOzet") < prova.index("Goc-MDORM.ps1")
    assert "Remove-Item -LiteralPath $klonSir" in goc
    assert 'Join-Path ([IO.Path]::GetTempPath()) ("mdorm-klon-"' in goc
    assert 'Join-Path ([string]$split.runtime_root) "sir"' in goc
