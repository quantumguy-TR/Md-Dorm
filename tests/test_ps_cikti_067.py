"""PowerShell değer döndüren .NET çağrıları boruya sızmasın."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
_CALL = re.compile(
    r"(?:"
    r"\.(?:Wait|Add|Remove|Insert|WaitForExit|Start|Set|Close|WriteLine|Invoke)\s*\("
    r"|\[(?:System\.)?IO\.File\]::"
    r"|\$[A-Za-z_][A-Za-z0-9_]*\.Append\s*\("
    r"|\bNew-Item\b"
    r"|\bAdd-Member\b"
    r"|\$sb\.Append\s*\("
    r"|\[regex\]::Match"
    r")",
    re.I,
)
_NAME = r"[A-Za-z_][A-Za-z0-9_]*"


def _mask(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "#":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
            out.append(" ")
            i += 1
            while i < n:
                if text[i] == "`" and quote == '"':
                    out.append(" ")
                    i += 1
                    if i < n:
                        out.append(" ")
                        i += 1
                    continue
                if text[i] == quote:
                    out.append(" ")
                    i += 1
                    break
                out.append(" " if text[i] != "\n" else "\n")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _match_brace(text: str, open_at: int) -> int:
    depth = 0
    for index in range(open_at, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return index
    return len(text) - 1


def _functions(text: str) -> list[tuple[str, int, int]]:
    spans: list[tuple[str, int, int]] = []
    for match in re.finditer(r"(?m)^[ \t]*function\s+(" + _NAME + ")", text):
        brace = text.find("{", match.end())
        if brace < 0:
            continue
        spans.append((match.group(1), brace, _match_brace(text, brace)))
    return spans


def _statement_ok(prefix: str, tail: str) -> bool:
    if re.search(r"\[\s*void\s*\]", prefix, re.I):
        return True
    if re.search(r"(?i)\$null\s*=", prefix):
        return True
    if re.search(r"(?<![=!<>])=(?!=)", prefix):
        return True
    if re.search(r"(?i)\b(if|elseif|while|until|foreach|for|return|throw)\b", prefix):
        return True
    end = len(tail)
    for sep in (";", "}"):
        pos = tail.find(sep)
        if pos >= 0:
            end = min(end, pos)
    return bool(re.search(r"(?i)\|\s*Out-Null\b", tail[:end]))


def ps_cikti_bulgulari(label: str, raw: str) -> list[str]:
    masked = _mask(raw)
    spans = _functions(masked)
    findings: list[str] = []
    for index, line in enumerate(masked.splitlines(), 1):
        for match in _CALL.finditer(line):
            prefix = line[: match.start()]
            for sep in (";", "{", "}"):
                pos = prefix.rfind(sep)
                if pos >= 0:
                    prefix = prefix[pos + 1 :]
            if _statement_ok(prefix, line[match.end() :]):
                continue
            owner = "betik"
            for name, start, end in spans:
                start_line = masked.count("\n", 0, start) + 1
                end_line = masked.count("\n", 0, end) + 1
                if start_line <= index <= end_line:
                    owner = name
                    break
            findings.append(f"{label}:{owner}:{index}: {line.strip()}")
            break
    return findings


def ps_cikti_dosyalar(root: Path) -> list[str]:
    found: list[str] = []
    for path in sorted(root.glob("*.ps1")):
        found.extend(ps_cikti_bulgulari(path.name, path.read_text(encoding="utf-8-sig")))
    return found


def test_dotnet_cagrisi_sifir_bulgu():
    assert ps_cikti_dosyalar(WIN) == []


def test_fonksiyon_icindeki_wait_sizintisi_yakalanir():
    text = """
function Ornek {
    param([byte[]]$Stdin)
    $kopya = $bellek
    try { $kopya.Wait(5000) } catch { }
    return ,$Stdin
}
"""
    found = ps_cikti_bulgulari("ornek.ps1", text)
    assert any("Ornek:" in item and ".Wait(" in item for item in found)
    temiz = text.replace("$kopya.Wait(5000)", "[void]$kopya.Wait(5000)")
    assert ps_cikti_bulgulari("ornek.ps1", temiz) == []


def test_add_member_ve_dosya_cagrisi_yakalanir():
    text = """
function Ornek {
    $govde | Add-Member -NotePropertyName surum -NotePropertyValue 1
    [IO.File]::WriteAllText($yol, $metin, $utf8)
    New-Item -ItemType Directory -Path $yol | Out-Null
    $sb.Append("a")
    [regex]::Match($metin, "a")
}
"""
    found = ps_cikti_bulgulari("ornek.ps1", text)
    assert any("Add-Member" in item for item in found)
    assert any("[IO.File]::" in item for item in found)
    assert any("Append" in item for item in found)
    assert any("Match" in item for item in found)
    assert not any("New-Item" in item for item in found)


def test_atama_ve_if_bulgu_degil():
    text = """
function Ornek {
    $bitti = $proc.WaitForExit(1000)
    if (-not $proc.Start()) { throw "yok" }
    [void]$liste.Add(1)
    $null = $kuyruk.Remove(1)
    $yazi.WriteLine("a") | Out-Null
}
"""
    assert ps_cikti_bulgulari("temiz.ps1", text) == []
