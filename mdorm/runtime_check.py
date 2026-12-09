"""Yeni sürümün çalışma modülleri. Göçten önce kurulumun sanal ortamında açılır."""

from __future__ import annotations

import importlib
import pkgutil


def runtime_import_report() -> dict:
    """Her mdorm modülünü içe aktarır. Eksik dağıtım göçten önce kapanır."""
    import mdorm

    failed: list[dict] = []
    for info in pkgutil.walk_packages(mdorm.__path__, prefix="mdorm."):
        try:
            importlib.import_module(info.name)
        except ModuleNotFoundError as exc:
            failed.append({"modul": info.name, "eksik": str(getattr(exc, "name", "") or ""), "hata": "ModuleNotFoundError"})
        except Exception as exc:
            failed.append({"modul": info.name, "eksik": "", "hata": type(exc).__name__})
    if failed:
        names = [item["eksik"] or item["modul"] for item in failed[:8]]
        shown = ", ".join(names)
        return {
            "uygun": False,
            "kod": "MODUL",
            "mesaj": f"Yeni sürüm açılmıyor. Eksik: {shown}. Göç başlamadı. Veritabanı değişmedi.",
            "eksik": failed,
        }
    return {"uygun": True, "kod": "MODUL", "mesaj": "Çalışma modülleri açıldı.", "eksik": []}


def main() -> int:
    from mdorm.machine_io import write_json

    report = runtime_import_report()
    write_json(report)
    return 0 if report["uygun"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
