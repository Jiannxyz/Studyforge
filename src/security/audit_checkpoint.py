"""Authenticate an audit checkpoint outside the SQLite database."""

import hmac
import json
import os
import sqlite3
from pathlib import Path
from tempfile import NamedTemporaryFile

from data.audit_repository import AuditRepository
from services.application_errors import PersistenceError

CHECKPOINT_FILENAME = ".studyforge-audit-checkpoint.json"
_EMPTY_MAC = bytes(32).hex()
_ERROR = "The StudyForge audit checkpoint could not be verified."


class AuditCheckpoint:
    """Verify the last sealed audit entry against the current database."""

    def __init__(self, path: Path, key: bytes, installation: str) -> None:
        """Bind the checkpoint path, audit key, and installation identifier."""
        self._path = path
        self._key = key
        self._installation = installation

    def verify(self, connection: sqlite3.Connection, *, required: bool) -> None:
        """Reject missing, modified, or truncated checkpoints when one is expected."""
        try:
            if self._path.is_symlink():
                raise PersistenceError(_ERROR)
            if not self._path.is_file():
                if required:
                    raise PersistenceError(_ERROR)
                return
            data = json.loads(self._path.read_text(encoding="utf-8"))
            event_id = data["event_id"]
            mac = data["event_mac"]
            if type(event_id) is not int or not 0 <= event_id < 2**63:
                raise PersistenceError(_ERROR)
            if not hmac.compare_digest(data["signature"], self._sign(event_id, mac)):
                raise PersistenceError(_ERROR)
            entry = AuditRepository(connection).at(event_id) if event_id else None
            actual = entry.event_mac.hex() if entry else _EMPTY_MAC
            if (event_id and entry is None) or not hmac.compare_digest(actual, mac):
                raise PersistenceError(_ERROR)
        except (OSError, UnicodeError, ValueError, TypeError, KeyError) as error:
            raise PersistenceError(_ERROR) from error

    def seal(self, connection: sqlite3.Connection) -> None:
        """Replace the checkpoint atomically after the audit chain has been verified."""
        entry = AuditRepository(connection).latest()
        event_id = entry.event_id if entry else 0
        mac = entry.event_mac.hex() if entry else _EMPTY_MAC
        data = {"event_id": event_id, "event_mac": mac, "signature": self._sign(event_id, mac)}
        scratch = None
        try:
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._path.parent,
                prefix=".studyforge-audit-",
                suffix=".tmp",
                delete=False,
            ) as handle:
                scratch = Path(handle.name)
                json.dump(data, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(scratch, self._path)
        except OSError as error:
            raise PersistenceError("StudyForge could not seal its audit checkpoint.") from error
        finally:
            if scratch is not None:
                scratch.unlink(missing_ok=True)

    def _sign(self, event_id: int, mac: str) -> str:
        """Authenticate the checkpoint event and associated installation."""
        message = json.dumps([self._installation, event_id, mac], separators=(",", ":"))
        return hmac.digest(
            self._key, b"StudyForge audit checkpoint v1\0" + message.encode(), "sha256"
        ).hex()
