"""Persistence for append-only security audit entries."""

import sqlite3
from collections.abc import Iterator
from dataclasses import astuple, dataclass


@dataclass(frozen=True)
class AuditEntry:
    """One stored audit event and the signatures that link it to its predecessor."""

    event_id: int
    occurred_at: int
    actor_id: int | None
    action: str
    outcome: str
    resource_type: str | None
    resource_id: int | None
    previous_mac: bytes
    event_mac: bytes


_SELECT = """
    SELECT event_id, occurred_at, actor_id, action, outcome, resource_type, resource_id,
           previous_mac, event_mac
    FROM security_audit
"""


class AuditRepository:
    """Store and read audit events within a caller-managed transaction."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Bind audit persistence to the caller's transaction."""
        self._connection = connection

    def latest(self) -> AuditEntry | None:
        """Return the last audit entry, if one exists."""
        row = self._connection.execute(_SELECT + " ORDER BY event_id DESC LIMIT 1").fetchone()
        return AuditEntry(*row) if row is not None else None

    def at(self, event_id: int) -> AuditEntry | None:
        """Read the entry named by an external checkpoint."""
        row = self._connection.execute(_SELECT + " WHERE event_id = ?", (event_id,)).fetchone()
        return AuditEntry(*row) if row is not None else None

    def in_order(self) -> Iterator[AuditEntry]:
        """Read the chain in append order."""
        for row in self._connection.execute(_SELECT + " ORDER BY event_id"):
            yield AuditEntry(*row)

    def append(self, entry: AuditEntry) -> None:
        """Insert a new entry without changing existing events."""
        self._connection.execute(
            """
            INSERT INTO security_audit (
                event_id, occurred_at, actor_id, action, outcome, resource_type,
                resource_id, previous_mac, event_mac
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            astuple(entry),
        )
