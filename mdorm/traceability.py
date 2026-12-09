"""Gereksinim izi. Kabul iddiası üretmez; 40a metni yoktur."""

from __future__ import annotations

import json
import re
from pathlib import Path

ID_RE = re.compile(r"MDM-[FIN]-\d{3}")
ROOT = Path(__file__).resolve().parents[1]
DURUM = ROOT / "traceability" / "durum.json"

# Yalnız tasarım paketinde tek tek veya aralık sınırı olarak yazılan kimlikler.
ALLOWED = {
    "MDM-F-001", "MDM-F-002", "MDM-F-003", "MDM-F-004", "MDM-F-005", "MDM-F-006",
    "MDM-F-007", "MDM-F-008", "MDM-F-009", "MDM-F-010", "MDM-F-011", "MDM-F-012",
    "MDM-F-013", "MDM-F-014", "MDM-F-015", "MDM-F-016", "MDM-F-017", "MDM-F-018",
    "MDM-F-019", "MDM-F-020", "MDM-F-021", "MDM-F-022", "MDM-F-023", "MDM-F-024",
    "MDM-F-027", "MDM-F-028", "MDM-F-029", "MDM-F-030", "MDM-F-031", "MDM-F-032",
    "MDM-F-033", "MDM-F-034", "MDM-F-035", "MDM-F-036",
    "MDM-I-001", "MDM-I-003", "MDM-I-004", "MDM-I-008", "MDM-I-012", "MDM-I-014",
    "MDM-I-015", "MDM-I-017", "MDM-I-018",
    "MDM-N-004", "MDM-N-005", "MDM-N-006", "MDM-N-007", "MDM-N-008", "MDM-N-010",
    "MDM-N-012", "MDM-N-013", "MDM-N-014", "MDM-N-020",
}
UNRESOLVED_RANGES = [
    "F-024…F-026 aralığındaki F-025 ve F-026 tek tek yazılmadı.",
    "I-005…I-007 aralığı açılmadı.",
    "N-002…N-004 aralığındaki N-002 ve N-003 tek tek yazılmadı.",
]


def _scan(paths: list[Path]) -> set[str]:
    found: set[str] = set()
    for path in paths:
        if path.is_dir():
            for file in path.rglob("*"):
                if file.name == "traceability.py" or ".venv" in file.parts:
                    continue
                if file.suffix in {".py", ".md", ".sql"}:
                    found.update(ID_RE.findall(file.read_text(encoding="utf-8", errors="replace")))
        elif path.exists():
            found.update(ID_RE.findall(path.read_text(encoding="utf-8", errors="replace")))
    return found


def build_report() -> dict:
    durum = json.loads(DURUM.read_text(encoding="utf-8"))
    code_ids = _scan([ROOT / "mdorm"])
    test_ids = _scan([ROOT / "tests"])
    rows = []
    for item in durum["maddeler"]:
        item_id = item["id"]
        rows.append(
            {
                **item,
                "kodda": item_id in code_ids,
                "testte": item_id in test_ids,
                "kabul_iddiasi": False,
            }
        )
    tested = [row for row in rows if row["sinif"] == "davranis_test_edildi"]
    return {
        "kabul_iddiasi": False,
        "kabul_matrisi": "40a ekte yok",
        "madde_sayisi_izlenen": len(rows),
        "davranisi_test_edilen": len(tested),
        "testi_olmayan_iddia": [row["id"] for row in tested if not row["testte"] or not row["kodda"]],
        "kodda_olup_kayitsiz": sorted(code_ids - {row["id"] for row in rows}),
        "izin_disi": sorted((code_ids | test_ids | {row["id"] for row in rows}) - ALLOWED),
        "acilmamis_araliklar": UNRESOLVED_RANGES,
        "maddeler": rows,
    }


def write_report(path: Path) -> Path:
    report = build_report()
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# İzlenebilirlik",
        "",
        "40a madde metinleri yoktur. Hiçbir satır kabul edildi demez.",
        "",
        f"İzlenen kimlik: {report['madde_sayisi_izlenen']}. Davranışı test edilen: {report['davranisi_test_edilen']}.",
        "",
        "| Kimlik | Sınıf | Kod | Test |",
        "| --- | --- | --- | --- |",
    ]
    for row in report["maddeler"]:
        lines.append(f"| {row['id']} | {row['sinif']} | {'evet' if row['kodda'] else 'hayır'} | {'evet' if row['testte'] else 'hayır'} |")
    path.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
