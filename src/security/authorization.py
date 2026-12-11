"""Centralized session, permission, ownership, and separation-of-duties checks."""

import sqlite3
from collections.abc import Set
from types import MappingProxyType

from data.authorization_repository import AuthorizationRepository
from security.authentication import Authentication
from services.application_errors import ApplicationError

_OWN = frozenset(
    {
        "course:read",
        "course:write",
        "topic:read",
        "topic:write",
        "assessment:read",
        "assessment:write",
        "session:read",
        "session:write",
        "preferences:read",
        "preferences:write",
        "dashboard:read",
        "undo:read",
        "undo:apply",
    }
)
ROLE_GRANTS = MappingProxyType(
    {
        "Student": _OWN,
        "Academic Adviser": frozenset({"advising:read", "study_plan:review"}),
        "Administrator": _OWN | {"account:manage", "role:assign"},
        "Auditor": frozenset({"audit:read"}),
    }
)


class AuthorizationDenied(ApplicationError):
    """An operation falls outside the account's effective access."""

    def __init__(self, message: str, *, actor: int | None = None) -> None:
        """Attach a safe denial message and the resolved actor for audit."""
        super().__init__(message)
        self.actor = actor


def compatible_roles(roles: Set[str]) -> bool:
    """Allow Student and Adviser together, with Administrator and Auditor each exclusive."""
    return roles <= ROLE_GRANTS.keys() and (
        len(roles) <= 1 or roles == {"Student", "Academic Adviser"}
    )


class Authorization:
    """Read live authorization data in the same transaction as the protected operation."""

    def __init__(self, auth: Authentication) -> None:
        """Use the supplied session validator for permission and scope checks."""
        self._auth = auth

    def require(self, connection: sqlite3.Connection, token: str, permission: str) -> int:
        """Resolve a valid session and require a permission from the approved catalog."""
        actor, permissions = self.current_permissions(connection, token)
        if permission not in permissions:
            raise AuthorizationDenied("This action is unavailable to your account.", actor=actor)
        return actor

    def current_permissions(
        self, connection: sqlite3.Connection, token: str
    ) -> tuple[int, frozenset[str]]:
        """Return the live grant intersection for the active session."""
        actor = self._auth.account_in_transaction(connection, token)
        grants = AuthorizationRepository(connection).grants(actor)
        if not compatible_roles(grants.keys()):
            raise AuthorizationDenied("This action is unavailable to your account.", actor=actor)
        return actor, frozenset().union(
            *(codes & ROLE_GRANTS[role] for role, codes in grants.items())
        )

    def require_owner(
        self, connection: sqlite3.Connection, actor: int, kind: str, record_id: int
    ) -> None:
        """Require an active record owned by the authorized actor."""
        if AuthorizationRepository(connection).owner(kind, record_id) != actor:
            raise AuthorizationDenied("This record is unavailable.")

    def require_adviser(
        self, connection: sqlite3.Connection, actor: int, learner_id: int | None
    ) -> None:
        """Require an explicit adviser assignment to a learner other than the actor."""
        if (
            learner_id is None
            or actor == learner_id
            or not AuthorizationRepository(connection).is_assigned(actor, learner_id)
        ):
            raise AuthorizationDenied("This advising action is unavailable.")
