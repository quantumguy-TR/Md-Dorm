"""pg_trgm ölçümü. Milyonluk kapasite iddiası yoktur. Eşik çağrıdan gelir."""

from __future__ import annotations

import time

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.party import _new_id, utcnow
from mdorm.turkish import normalize_title

_CITIES = ("İstanbul", "Iğdır", "Şırnak", "izmir", "Çanakkale")


def seed_parties(session: Session, count: int) -> dict:
    if count < 1 or count > 20000:
        raise MdormError("LAB", "Arama kümesi 1 ile 20000 satırdır. Milyonluk küme yazılmaz.", 422)
    now = utcnow()
    for index in range(count):
        city = _CITIES[index % len(_CITIES)]
        title = f"SENTETIK {city} Unvan {index:05d}"
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, scope_note, source,
                  valid_from, recorded_at, requested_by, requested_by_position
                ) VALUES (
                  :id, :code, 'TUZEL', :title, :norm, 'TR', NULL, 'SENTETIK olcum. Gercek unvan degil.',
                  'AKTIF', 1, 'IC', ARRAY['702'], ARRAY['04'], 'SENTETIK', 'API',
                  DATE '2026-01-01', :now, 'lab', 'POZ-LAB'
                )
                """
            ),
            {"id": _new_id(), "code": f"FZ-{index:07d}", "title": title, "norm": normalize_title(title), "now": now},
        )
    return {"adet": count, "etiket": "SENTETIK", "kapasite_iddiasi": False}


def measure(base_url: str, queries: list[str], esik: float, repeats: int) -> dict:
    samples = []
    hits = []
    with httpx.Client(base_url=base_url, timeout=10) as client:
        login = client.post("/giris", data={"position_code": "POZ-MDM-KONTROL-01"})
        if login.status_code not in {200, 303}:
            raise RuntimeError("oturum")
        for _ in range(repeats):
            for query in queries:
                started = time.perf_counter()
                response = client.get("/v1/parties", params={"q": query, "benzerlik": esik})
                elapsed = (time.perf_counter() - started) * 1000
                samples.append(elapsed)
                if response.status_code != 200:
                    hits.append({"sorgu": query, "http": response.status_code, "ms": round(elapsed, 2)})
                else:
                    hits.append({"sorgu": query, "http": 200, "adet": len(response.json()["items"]), "ms": round(elapsed, 2)})
    samples.sort()
    def pct(rank: float) -> float:
        if not samples:
            return 0
        index = min(len(samples) - 1, max(0, int(round(rank * (len(samples) - 1)))))
        return round(samples[index], 2)

    p95 = pct(0.95)
    return {
        "motor": "postgresql-pg_trgm",
        "esik": esik,
        "esik_kaynagi": "cagri",
        "varsayilan_0_3": False,
        "sorgu_sayisi": len(samples),
        "p50_ms": pct(0.50),
        "p95_ms": p95,
        "p99_ms": pct(0.99),
        "spec_ms": 2000,
        "spec_kaynak": "Tasarım paketi §11.3 bulanık arama ≤ 2 s",
        "p95_sonuc": "PASS" if p95 <= 2000 else "FAIL",
        "milyon_iddiasi": False,
        "ornekler": hits[:8],
        "normalizasyon": "tr-TR buyuk harf ve hukuki ek katlama",
    }
