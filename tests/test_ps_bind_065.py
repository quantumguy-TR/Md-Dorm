"""PowerShell parametre adı ile atama çakışması. Sıfır bulgu gerekir."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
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


def _match_paren(text: str, open_at: int) -> int:
    depth = 0
    for index in range(open_at, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    return len(text) - 1


def _param_name(part: str) -> str | None:
    """Köşeli ve yuvarlak ayraç içindeki `$true` parametre adı değildir."""
    depth = 0
    index = 0
    while index < len(part):
        ch = part[index]
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch == "$" and depth == 0:
            match = re.match(rf"({_NAME})", part[index + 1 :])
            if match:
                return match.group(1)
        index += 1
    return None


def _default_info(part: str, name: str) -> tuple[bool, list[str]]:
    depth = 0
    index = 0
    seen = False
    while index < len(part):
        ch = part[index]
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif not seen and ch == "$" and depth == 0:
            match = re.match(rf"{re.escape(name)}(?!\w)", part[index + 1 :])
            if match:
                seen = True
                index += 1 + len(name)
                continue
        elif seen and depth == 0 and ch == "=" and (index == 0 or part[index - 1] not in "=!<>") and (index + 1 >= len(part) or part[index + 1] != "="):
            rhs = part[index + 1 :]
            names: list[str] = []
            nested = 0
            cursor = 0
            while cursor < len(rhs):
                mark = rhs[cursor]
                if mark in "([":
                    nested += 1
                elif mark in ")]":
                    nested = max(0, nested - 1)
                elif mark == "$" and nested == 0:
                    found = re.match(rf"({_NAME})", rhs[cursor + 1 :])
                    if found:
                        names.append(found.group(1))
                        cursor += len(found.group(1))
                cursor += 1
            return True, names
        index += 1
    return False, []


def _params(block: str) -> list[tuple[str, bool, bool, bool, list[str]]]:
    found: list[tuple[str, bool, bool, bool, list[str]]] = []
    depth = 0
    current: list[str] = []
    parts: list[str] = []
    for ch in block:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            current.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    if "".join(current).strip():
        parts.append("".join(current))
    for part in parts:
        name = _param_name(part)
        if not name:
            continue
        has_default, default_vars = _default_info(part, name)
        found.append(
            (
                name,
                bool(re.search(r"\[\s*switch\s*\]", part, re.I)),
                bool(re.search(r"\[\s*ref\s*\]", part, re.I)),
                has_default,
                default_vars,
            )
        )
    return found


def _param_span(text: str, start: int, end: int) -> tuple[int, int, list[tuple[str, bool, bool, bool, list[str]]]] | None:
    match = re.search(r"(?i)\bparam\s*\(", text[start:end])
    if not match:
        return None
    open_at = start + match.end() - 1
    close_at = _match_paren(text, open_at)
    return open_at, close_at, _params(text[open_at + 1 : close_at])


def _functions(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for match in re.finditer(r"(?m)^[ \t]*function\s+" + _NAME, text):
        brace = text.find("{", match.end())
        if brace < 0:
            continue
        spans.append((brace, _match_brace(text, brace)))
    return spans


def _assignments(body: str) -> list[str]:
    names: list[str] = []
    scope = r"(?:script:|global:|local:)?"
    patterns = (
        rf"(?i)foreach\s*\(\s*\${scope}({_NAME})\s+in\b",
        rf"(?i)foreach\s*\(\s*\$\{{{scope}({_NAME})\}}\s+in\b",
        rf"(?i)\[(?:[\w.]+\.)?\w+\]\s*\${scope}({_NAME})\s*=",
        rf"(?i)\[(?:[\w.]+\.)?\w+\]\s*\$\{{{scope}({_NAME})\}}\s*=",
        rf"(?<![\w.])\${scope}({_NAME})\s*\+=",
        rf"(?<![\w.])\${scope}({_NAME})\s*(?<![=!<>])=(?!=)",
        rf"(?i)\$\{{{scope}({_NAME})\}}\s*\+=",
        rf"(?i)\$\{{{scope}({_NAME})\}}\s*(?<![=!<>])=(?!=)",
    )
    for pattern in patterns:
        names.extend(re.findall(pattern, body))
    return names


def _cmdlet_assignments(body: str) -> list[str]:
    """Set-Variable ve New-Variable. Tırnaklı ad da sayılır. Yorum satırı sayılmaz."""
    found: list[str] = []
    for line in body.splitlines():
        code = line.split("#", 1)[0]
        if not re.search(r"(?i)\b(?:Set-Variable|New-Variable)\b", code):
            continue
        named = re.search(rf"(?i)\b(?:Set-Variable|New-Variable)\b.*?-Name\s+['\"]?({_NAME})", code)
        if named:
            found.append(named.group(1))
            continue
        positional = re.search(rf"(?i)\b(?:Set-Variable|New-Variable)\s+({_NAME})\b", code)
        if positional:
            found.append(positional.group(1))
    return found


def _bound_assignments(body: str) -> list[str]:
    found: list[str] = []
    for line in body.splitlines():
        code = line.split("#", 1)[0]
        found.extend(re.findall(rf"(?i)\$PSBoundParameters\s*\[\s*['\"]({_NAME})['\"]\s*\]\s*=(?!=)", code))
        found.extend(re.findall(rf"(?i)\$PSBoundParameters\.({_NAME})\s*=(?!=)", code))
    return found


def ps_bind_metin(label: str, raw: str) -> list[str]:
    findings: list[str] = []
    masked = _mask(raw)
    spans = _functions(masked)
    covered: list[tuple[int, int]] = []

    def consider(scope: str, start: int, end: int) -> None:
        parsed = _param_span(masked, start, end)
        if not parsed:
            return
        _open, close, params = parsed
        body = masked[close + 1 : end]
        raw_body = raw[close + 1 : end]
        for declared, is_switch, _is_ref, has_default, default_vars in params:
            if is_switch and has_default:
                findings.append(f"{label}:{scope}: switch varsayılanı ${declared}")
            for var in default_vars:
                if var.casefold() == declared.casefold() and var != declared:
                    findings.append(f"{label}:{scope}: varsayılan harf büyüklüğü ${declared} ile ${var}")
        for assigned in _assignments(body) + _cmdlet_assignments(raw_body) + _bound_assignments(raw_body):
            for declared, is_switch, is_ref, _has_default, _default_vars in params:
                if assigned.casefold() != declared.casefold():
                    continue
                if is_ref and assigned == declared:
                    findings.append(f"{label}:{scope}: ref ataması ${assigned}")
                elif is_switch:
                    findings.append(f"{label}:{scope}: switch ataması ${assigned}")
                elif assigned != declared:
                    findings.append(f"{label}:{scope}: harf büyüklüğü ${declared} ile ${assigned}")

    for brace, close in spans:
        consider("fonksiyon", brace, close)
        covered.append((brace, close))
    script = masked
    for brace, close in reversed(covered):
        script = script[: brace] + (" " * (close - brace + 1)) + script[close + 1 :]
    consider("betik", 0, len(script))
    return findings


def ps_bind_bulgulari(root: Path) -> list[str]:
    findings: list[str] = []
    for path in sorted(root.glob("*.ps1")):
        findings.extend(ps_bind_metin(path.name, path.read_text(encoding="utf-8-sig")))
    return findings


def test_ps_parametre_atamasi_sifir_bulgu():
    assert ps_bind_bulgulari(WIN) == []


def test_attribute_ilk_tokeni_parametreyi_gizlemez():
    text = """
param(
    [Parameter(Mandatory = $true)][string]$Yol,
    [switch]$Ham
)
$yol = 1
Set-Variable -Name Ham -Value 1
${Yol} += 2
$script:yol = 3
$global:Ham = 4
New-Variable -Name "ham" -Value 5
"""
    found = ps_bind_metin("ornek.ps1", text)
    assert any("harf büyüklüğü $Yol ile $yol" in item for item in found)
    assert any("switch ataması $Ham" in item for item in found)
    assert any("switch ataması $ham" in item for item in found)
    assert not any("$true" in item for item in found)


def test_ayni_harf_switch_olmayan_atama_bulgu_degil():
    text = """
function Ornek {
    param([Parameter(Mandatory = $true)][string]$Ad)
    $Ad = 1
    $script:Ad += 2
}
"""
    assert ps_bind_metin("ayni.ps1", text) == []


def test_varsayilan_bound_ve_ref():
    text = """
param(
    [switch]$Ham = $true,
    [string]$Yol = $yol,
    [string]$Ad = "",
    [ref]$Sonuc
)
$PSBoundParameters['Ham'] = $false
$PSBoundParameters.ContainsKey("Ad")
$Sonuc.Value = 1
$Sonuc = 2
"""
    found = ps_bind_metin("ref.ps1", text)
    assert any("switch varsayılanı $Ham" in item for item in found)
    assert any("varsayılan harf büyüklüğü $Yol ile $yol" in item for item in found)
    assert any("switch ataması $Ham" in item for item in found)
    assert any("ref ataması $Sonuc" in item for item in found)
    assert not any("$Ad" in item and "ContainsKey" in item for item in found)
    assert not any(item.endswith("$Ad") for item in found)
