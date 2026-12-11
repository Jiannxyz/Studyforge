"""Authenticated audit chaining for SQLite-backed protected operations."""

import hmac
import json
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from time import time

from data.audit_repository import AuditEntry, AuditRepository
from services.application_errors import PersistenceError

_GENESIS = bytes(32)


class AuditLog:
    """Sign audit entries with the audit key supplied by startup."""

    def __init__(self, key: bytes, *, clock: Callable[[], float] = time) -> None:
        """Bind the audit signing key and timestamp source."""
        if not isinstance(key, bytes) or len(key) < 32:
            raise PersistenceError("The configured audit key is invalid.")
        self._key = key
        self._clock = clock

    def record_authentication(
        self, connection: sqlite3.Connection, action: str, outcome: str, actor_id: int | None
    ) -> None:
        """Record authentication metadata with the same transaction as the auth operation."""
        self.append(connection, action=action, outcome=outcome, actor_id=actor_id)

    def append(
        self,
        connection: sqlite3.Connection,
        *,
        action: str,
        outcome: str,
        actor_id: int | None,
        resource_type: str | None = None,
        resource_id: int | None = None,
    ) -> None:
        """Append a signed event with identifiers and outcomes supplied by the service."""
        if connection.autocommit is not False or not connection.in_transaction:
            raise PersistenceError("Audit logging requires a managed database transaction.")
        repository = AuditRepository(connection)
        previous = repository.latest()
        if previous is not None and not self._valid_mac(previous):
            raise PersistenceError("The audit chain could not be verified.")
        entry = AuditEntry(
            1 if previous is None else previous.event_id + 1,
            int(self._clock()),
            actor_id,
            action,
            outcome,
            resource_type,
            resource_id,
            _GENESIS if previous is None else previous.event_mac,
            b"",
        )
        repository.append(replace(entry, event_mac=self._mac(entry)))

    def verify_chain(self, connection: sqlite3.Connection) -> bool:
        """Check all retained entries in order for signature or continuity violations."""
        previous_mac = _GENESIS
        for expected_id, entry in enumerate(AuditRepository(connection).in_order(), start=1):
            if (
                entry.event_id != expected_id
                or not hmac.compare_digest(entry.previous_mac, previous_mac)
                or not self._valid_mac(entry)
            ):
                return False
            previous_mac = entry.event_mac
        return True

    def _valid_mac(self, entry: AuditEntry) -> bool:
        """Compare an event's stored MAC with the recalculated signature."""
        return hmac.compare_digest(entry.event_mac, self._mac(entry))

    def _mac(self, entry: AuditEntry) -> bytes:
        """Authenticate the event fields and previous MAC in canonical form."""
        fields = (
            entry.event_id,
            entry.occurred_at,
            entry.actor_id,
            entry.action,
            entry.outcome,
            entry.resource_type,
            entry.resource_id,
        )
        payload = json.dumps(fields, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        return hmac.digest(self._key, entry.previous_mac + payload, "sha256")
