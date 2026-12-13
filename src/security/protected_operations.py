"""Run application operations under a live, audited authorization decision."""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from app_logging import logger
from data.authorization_repository import AuthorizationRepository
from data.sqlite_connection import sqlite_transaction
from security.audit import AuditLog
from security.audit_checkpoint import AuditCheckpoint
from security.authentication import Authentication, SessionUnavailableError
from security.authorization import Authorization, AuthorizationDenied
from services.application_errors import (
    ConflictError,
    NotFoundError,
    PersistenceError,
    ValidationError,
)


class ProtectedOperations:
    """Bind a production service to one opaque session and one database."""

    def __init__(
        self,
        database: Path,
        token: str,
        auth: Authentication,
        audit: AuditLog,
        checkpoint: AuditCheckpoint,
    ) -> None:
        """Bind one session to protected operations and its audit dependencies."""
        self._database = database
        self._token = token
        self._auth = auth
        self._audit = audit
        self._checkpoint = checkpoint
        self.authorization = Authorization(auth)

    def reauthenticate(self, password: str) -> None:
        """Require the current actor to confirm their password before an admin operation."""
        self._auth.reauthenticate(self._token, password)

    def current_permissions(self) -> frozenset[str]:
        """Read an active session's permissions for presentation."""
        try:
            with sqlite_transaction(self._database) as connection:
                _, permissions = self.authorization.current_permissions(connection, self._token)
                return permissions
        except (AuthorizationDenied, SessionUnavailableError) as denial:
            actor = denial.actor if isinstance(denial, AuthorizationDenied) else None
            self._log_failed("workspace.permissions", "denied", actor, None)
            raise
        except sqlite3.Error as error:
            logger.error("StudyForge could not read workspace permissions.")
            raise PersistenceError(
                "StudyForge could not read the workspace permissions."
            ) from error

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
        return self._run(
            lambda connection: self.authorization.require(connection, self._token, permission),
            operation,
            write=write,
            scope=scope,
            action=action or permission,
            audit_target=audit_target,
        )

    def run_own_account[T](
        self,
        operation: Callable[[sqlite3.Connection, int], T],
        *,
        action: str,
        write: bool = False,
    ) -> T:
        """Run a self-service operation using only the verified session's account ID."""
        return self._run(
            lambda connection: self.authorization.current_permissions(connection, self._token)[0],
            operation,
            write=write,
            scope=None,
            action=action,
            audit_target=None,
        )

    def _run[T](
        self,
        identify: Callable[[sqlite3.Connection], int],
        operation: Callable[[sqlite3.Connection, int], T],
        *,
        write: bool,
        scope: tuple[str, int] | None,
        action: str,
        audit_target: tuple[str, int] | None,
    ) -> T:
        actor = None
        try:
            with sqlite_transaction(self._database) as connection:
                if write:
                    AuthorizationRepository(connection).reserve_write()
                    self._checkpoint.verify(connection, required=True)
                actor = identify(connection)
                if scope is not None:
                    self.authorization.require_owner(connection, actor, *scope)
                result = operation(connection, actor)
                if write:
                    self._log(connection, action, "success", actor, scope or audit_target)
                return result
        except (AuthorizationDenied, SessionUnavailableError) as denial:
            if actor is None and isinstance(denial, AuthorizationDenied):
                actor = denial.actor
            self._log_failed(action, "denied", actor, scope or audit_target)
            raise
        except (ConflictError, NotFoundError, ValidationError):
            if write:
                self._log_failed(action, "failure", actor, scope or audit_target)
            raise
        except PersistenceError:
            logger.error("StudyForge could not complete a protected storage operation.")
            raise
        except sqlite3.Error as error:
            logger.error("StudyForge could not complete a protected storage operation.")
            raise PersistenceError(
                "StudyForge could not complete the database operation."
            ) from error

    def _log_failed(
        self, action: str, outcome: str, actor: int | None, scope: tuple[str, int] | None
    ) -> None:
        """Record a safe outcome in a separate transaction after a failed protected action."""
        try:
            with sqlite_transaction(self._database) as connection:
                AuthorizationRepository(connection).reserve_write()
                self._checkpoint.verify(connection, required=True)
                self._log(connection, action, outcome, actor, scope)
        except sqlite3.Error as error:
            logger.error("StudyForge could not record an audit event.")
            raise PersistenceError("StudyForge could not record the failed action.") from error

    def _log(
        self,
        connection: sqlite3.Connection,
        action: str,
        outcome: str,
        actor: int | None,
        scope: tuple[str, int] | None,
    ) -> None:
        """Validate the audit target and append a protected-operation event."""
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
