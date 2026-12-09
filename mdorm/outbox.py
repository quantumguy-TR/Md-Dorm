"""İşlem içi outbox. MDM-I-001 MDM-I-014. Canlı RabbitMQ bu pakette kapalıdır."""

from __future__ import annotations

import json
from pathlib import Path

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session


def consume_simulated(session: Session, directory: Path, now) -> dict:
    """Tüketici kimliğiyle yineleme. Canlı kuyruk değildir."""
    accepted = 0
    duplicates = 0
    dead = 0
    for path in sorted(directory.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        message_id = str(payload.get("id") or "")
        if not message_id:
            already = session.execute(text("SELECT 1 FROM dead_letter WHERE id = :id"), {"id": path.stem}).scalar()
            if not already:
                session.execute(
                    text("INSERT INTO dead_letter (id, message_id, reason, payload, created_at) VALUES (:id, '', 'KIMLIK_YOK', :payload, :now)"),
                    {"id": path.stem, "payload": Jsonb(payload), "now": now},
                )
            dead += 1
            continue
        exists = session.execute(text("SELECT 1 FROM consumer_inbox WHERE message_id = :id"), {"id": message_id}).scalar()
        if exists:
            duplicates += 1
            continue
        session.execute(
            text("INSERT INTO consumer_inbox (message_id, consumed_at) VALUES (:id, :now)"),
            {"id": message_id, "now": now},
        )
        accepted += 1
    return {"kabul": accepted, "yineleme": duplicates, "olü": dead}


def publish_pending(session: Session, directory: Path) -> int:
    directory.mkdir(parents=True, exist_ok=True)
    rows = session.execute(
        text(
            """
            SELECT id, type, subject, payload, correlation_id, schema_version, created_at
            FROM outbox_event WHERE published_at IS NULL ORDER BY created_at
            """
        )
    ).mappings()
    count = 0
    for row in rows:
        event = {
            "specversion": "1.0",
            "id": row["id"],
            "source": "mdorm",
            "type": row["type"],
            "subject": row["subject"],
            "time": row["created_at"].isoformat(),
            "datacontenttype": "application/json",
            "dataschema": f"mdorm://events/{row['type']}/{row['schema_version']}",
            "correlationid": row["correlation_id"],
            "data": row["payload"],
        }
        (directory / f"{row['id']}.json").write_text(json.dumps(event, ensure_ascii=False), encoding="utf-8")
        session.execute(text("UPDATE outbox_event SET published_at = now() WHERE id = :id AND published_at IS NULL"), {"id": row["id"]})
        count += 1
    return count
