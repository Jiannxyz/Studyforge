"""Authenticated audit chaining for SQLite-backed protected operations."""

import hmac
import json
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from time import time

from data.audit_repository import AuditEntry, AuditRepository
from services.account_port import AuditFailure, AuditVerification, AuditVerificationStatus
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
        """Return an explicit Boolean for startup, sealing and recovery callers."""
        result = self.verify_chain_detailed(connection)
        return result.status is AuditVerificationStatus.VERIFIED

    def verify_chain_detailed(self, connection: sqlite3.Connection) -> AuditVerification:
        """Check the retained chain in order and report the first identifiable failure."""
        previous_mac = _GENESIS
        verified_entries = 0
        entries = AuditRepository(connection).in_order()
        try:
            for expected_id, entry in enumerate(entries, start=1):
                failure = self._entry_failure(entry, expected_id, previous_mac)
                if failure is not None:
                    return AuditVerification(
                        status=AuditVerificationStatus.INVALID,
                        first_invalid_entry_id=(
                            expected_id if failure is AuditFailure.MISSING_ENTRY else entry.event_id
                        ),
                        reason=failure,
                        verified_entries=verified_entries,
                    )
                previous_mac = entry.event_mac
                verified_entries += 1
        except sqlite3.Error:
            return AuditVerification(
                status=AuditVerificationStatus.UNAVAILABLE,
                reason=AuditFailure.VERIFICATION_UNAVAILABLE,
                verified_entries=verified_entries,
            )
        return AuditVerification(
            status=AuditVerificationStatus.VERIFIED, verified_entries=verified_entries
        )

    def _entry_failure(
        self, entry: AuditEntry, expected_id: int, previous_mac: bytes
    ) -> AuditFailure | None:
        """Check sequence, previous link, then entry HMAC in that order."""
        if entry.event_id != expected_id:
            return (
                AuditFailure.MISSING_ENTRY
                if entry.event_id > expected_id
                else AuditFailure.ENTRY_SEQUENCE_MISMATCH
            )
        if not isinstance(entry.previous_mac, bytes) or not hmac.compare_digest(
            entry.previous_mac, previous_mac
        ):
            return AuditFailure.PREVIOUS_LINK_MISMATCH
        try:
            valid = self._valid_mac(entry)
        except (TypeError, ValueError):
            # A malformed stored value cannot authenticate as an audit entry.
            valid = False
        return None if valid else AuditFailure.ENTRY_INTEGRITY_MISMATCH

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
