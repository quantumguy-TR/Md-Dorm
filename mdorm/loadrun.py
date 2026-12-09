"""Eşzamanlı decide ölçümü. Spec §5.4 eşikleri yumuşatılmaz.

Altın kural yayınlanmadan çalışırsa histogram KURAL_YOK ağırlıklı olur.
Bu, dolu kural ölçümü sayılmaz.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx


def _percentile(samples: list[float], rank: float) -> float | None:
    if not samples:
        return None
    ordered = sorted(samples)
    index = min(len(ordered) - 1, max(0, int(round(rank * (len(ordered) - 1)))))
    return round(ordered[index], 2)


def benchmark(base_url: str, seconds: float, concurrency: int = 1, warmup: float = 2) -> dict:
    if seconds <= 0 or seconds > 120:
        raise ValueError("pencere")
    if concurrency < 1 or concurrency > 32:
        raise ValueError("eszaman")
    facts = (
        {"tutar_tl": 10},
        {"tutar_tl": 100},
        {"tutar_tl": 400},
        {},
    )
    samples: list[float] = []
    outcomes: dict[str, int] = {}
    http_codes: dict[str, int] = {}
    failures = 0
    lock = threading.Lock()
    stop = time.perf_counter() + warmup + seconds
    warmup_until = time.perf_counter() + warmup

    def worker(worker_id: int) -> None:
        nonlocal failures
        with httpx.Client(base_url=base_url, timeout=5) as client:
            login = client.post("/giris", data={"position_code": "POZ-KURAL-YAZAR-01"})
            if login.status_code not in {200, 303}:
                with lock:
                    failures += 1
                return
            index = 0
            while time.perf_counter() < stop:
                index += 1
                fact = facts[(worker_id + index) % len(facts)]
                error_path = index % 17 == 0
                body = {
                    "decision_key": "FATURA_ONAY",
                    "transaction": {"system": "sentetik", "type": "fatura", "ref": f"YUK-{worker_id}-{index}", "at": "2026-11-08T10:00:00+03:00"},
                    "context": {"firma": "702", "sektor": "04"},
                    "facts": fact,
                }
                if error_path:
                    body = {"decision_key": "FATURA_ONAY"}
                started = time.perf_counter()
                try:
                    response = client.post(body and "/v1/decide", headers={"Idempotency-Key": f"yuk-{worker_id}-{index}"}, json=body)
                    code = response.status_code
                    outcome = str(response.json().get("outcome")) if code == 200 else f"HTTP_{code}"
                except httpx.HTTPError:
                    code = 0
                    outcome = "ISTISNA"
                elapsed = (time.perf_counter() - started) * 1000
                if time.perf_counter() < warmup_until:
                    continue
                with lock:
                    samples.append(elapsed)
                    outcomes[outcome] = outcomes.get(outcome, 0) + 1
                    http_codes[str(code)] = http_codes.get(str(code), 0) + 1
                    if code != 200:
                        failures += 1

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        list(pool.map(worker, range(concurrency)))
    count = len(samples)
    rate = (count / seconds) * 60 if seconds else 0
    p95 = _percentile(samples, 0.95)
    return {
        "ortam": "bulut-sanal-makine",
        "adres": base_url,
        "yol": "/v1/decide",
        "kural": "FATURA-ONAY-SENTETIK",
        "veri_kumesi": "lab/sentetik-fatura.json",
        "kural_satiri": 3,
        "vurus": "FIRST",
        "eszaman": concurrency,
        "isinma_saniye": warmup,
        "saniye": seconds,
        "cagri": count,
        "hata": failures,
        "sonuclar": outcomes,
        "http": http_codes,
        "p50_ms": _percentile(samples, 0.50),
        "p95_ms": p95,
        "p99_ms": _percentile(samples, 0.99),
        "dakika_hizi": round(rate, 1),
        "spec": {"p95_ms": 300, "dakika": 10000, "kaynak": "Tasarım paketi §5.4 MDM-I-018"},
        "p95_sonuc": "PASS" if p95 is not None and p95 <= 300 else "FAIL",
        "hiz_sonuc": "PASS" if rate >= 10000 else "FAIL",
        "sla_iddiasi": False,
        "logo_kaniti": False,
        "uretim_esigi": False,
    }
