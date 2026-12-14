"""Append-only, hash-chained audit log."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from agentorch.db.models import AuditLog

GENESIS = "0" * 64
_LOCK_KEY = 7_001  # serializes appends so the chain stays linear


def _digest(
    prev: str, at: datetime, actor: str, action: str, run_id: str | None, detail: dict[str, Any]
) -> str:
    stamp = at.astimezone(UTC).isoformat()
    body = json.dumps([prev, stamp, actor, action, run_id, detail], sort_keys=True, default=str)
    return hashlib.sha256(body.encode()).hexdigest()


def append(
    session: Session, actor: str, action: str, run_id: str | None, detail: dict[str, Any]
) -> None:
    """Add one audit row inside the caller's transaction."""
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    prev = session.scalar(select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)) or GENESIS
    at = datetime.now(UTC)
    session.add(
        AuditLog(
            at=at,
            actor=actor,
            action=action,
            run_id=run_id,
            detail=detail,
            prev_hash=prev,
            hash=_digest(prev, at, actor, action, run_id, detail),
        )
    )


def verify_chain(session: Session) -> int | None:
    """Return the id of the first broken row, or None if the chain is intact."""
    prev = GENESIS
    for row in session.scalars(select(AuditLog).order_by(AuditLog.id)):
        if row.prev_hash != prev or row.hash != _digest(
            prev, row.at, row.actor, row.action, row.run_id, row.detail
        ):
            return row.id
        prev = row.hash
    return None
