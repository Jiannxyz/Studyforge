"""Run application operations under a live, audited authorization decision."""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from data.authorization_repository import AuthorizationRepository
from data.sqlite_connection import sqlite_transaction
from security.audit import AuditLog
from security.authentication import Authentication, SessionUnavailableError
from security.authorization import Authorization, AuthorizationDenied
from services.application_errors import PersistenceError


class ProtectedOperations:
    """Bind a production service to one opaque session and one database."""

    def __init__(self, database: Path, token: str, auth: Authentication, audit: AuditLog) -> None:
        self._database = database
        self._token = token
        self._auth = auth
        self._audit = audit
        self.authorization = Authorization(auth)

    def reauthenticate(self, password: str) -> None:
        """Require the current actor to confirm their password before an admin operation."""
        self._auth.reauthenticate(self._token, password)

    def require_additional(self, connection: sqlite3.Connection, permission: str) -> None:
        """Require a second permission within an existing protected operation."""
        self.authorization.require(connection, self._token, permission)

    def run[T](
        self,
        permission: str,
        operation: Callable[[sqlite3.Connection, int], T],
        *,
        write: bool = False,
        scope: tuple[str, int] | None = None,
        action: str | None = None,
        audit_target: tuple[str, int] | None = None,
    ) -> T:
        """Validate permissions and scope before reading or changing business data."""
        actor = None
        try:
            with sqlite_transaction(self._database) as connection:
                if write:
                    AuthorizationRepository(connection).reserve_write()
                actor = self.authorization.require(connection, self._token, permission)
                if scope is not None:
                    self.authorization.require_owner(connection, actor, *scope)
                result = operation(connection, actor)
                if write:
                    self._log(
                        connection, action or permission, "success", actor, scope or audit_target
                    )
                return result
        except (AuthorizationDenied, SessionUnavailableError) as denial:
            if actor is None and isinstance(denial, AuthorizationDenied):
                actor = denial.actor
            try:
                with sqlite_transaction(self._database) as connection:
                    AuthorizationRepository(connection).reserve_write()
                    self._log(
                        connection, action or permission, "denied", actor, scope or audit_target
                    )
            except sqlite3.Error as error:
                raise PersistenceError("StudyForge could not record the denied action.") from error
            raise
        except sqlite3.Error as error:
            raise PersistenceError(
                "StudyForge could not complete the database operation."
            ) from error

    def _log(
        self,
        connection: sqlite3.Connection,
        action: str,
        outcome: str,
        actor: int | None,
        scope: tuple[str, int] | None,
    ) -> None:
        kind, record_id = scope or (None, None)
        safe_id = record_id if type(record_id) is int and 1 <= record_id < 2**63 else None
        self._audit.append(
            connection,
            action=action,
            outcome=outcome,
            actor_id=actor,
            resource_type=kind,
            resource_id=safe_id,
        )
