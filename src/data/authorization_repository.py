"""Persistence for role assignments and scope checks."""

import sqlite3
from collections.abc import Mapping, Set

from services.application_errors import PersistenceError

_OWNERS = {
    "course": """
        SELECT owner_id FROM courses WHERE course_id = ? AND deleted_at IS NULL
    """,
    "topic": """
        SELECT c.owner_id FROM topics AS t JOIN courses AS c USING (course_id)
        WHERE t.topic_id = ? AND t.deleted_at IS NULL AND c.deleted_at IS NULL
    """,
    "assessment_result": """
        SELECT c.owner_id FROM assessment_results AS a
        JOIN topics AS t USING (topic_id) JOIN courses AS c USING (course_id)
        WHERE a.result_id = ? AND a.deleted_at IS NULL AND t.deleted_at IS NULL
            AND c.deleted_at IS NULL
    """,
    "study_session": """
        SELECT c.owner_id FROM study_sessions AS s
        JOIN topics AS t USING (topic_id) JOIN courses AS c USING (course_id)
        WHERE s.session_id = ? AND s.deleted_at IS NULL AND t.deleted_at IS NULL
            AND c.deleted_at IS NULL
    """,
}


class AuthorizationRepository:
    """Read and update authorization data in a caller-managed transaction."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Bind role and scope queries to the caller's transaction."""
        self._connection = connection

    def initialize_roles(self, grants: Mapping[str, Set[str]]) -> None:
        """Seed the approved baseline once, preserving subsequent assignments and revocations."""
        codes = sorted(set().union(*grants.values()))
        format_update = self._connection.execute(
            "INSERT OR IGNORE INTO security_state (name, value) VALUES ('permission_format', '1')"
        )
        if format_update.rowcount:
            self._connection.executemany(
                "UPDATE permissions SET code = ? WHERE code = ?",
                ((code, code.replace(":", ".")) for code in codes),
            )
        cursor = self._connection.execute(
            "INSERT OR IGNORE INTO security_state (name, value) VALUES ('role_matrix', '1')"
        )
        if cursor.rowcount == 0:
            return
        self._connection.executemany(
            "INSERT OR IGNORE INTO roles (name) VALUES (?)", ((role,) for role in grants)
        )
        self._connection.executemany(
            "INSERT OR IGNORE INTO permissions (code) VALUES (?)", ((code,) for code in codes)
        )
        self._connection.executemany(
            """
            INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
            SELECT r.id, p.id FROM roles AS r CROSS JOIN permissions AS p
            WHERE r.name = ? AND p.code = ?
            """,
            ((role, code) for role, permissions in grants.items() for code in sorted(permissions)),
        )

    def reserve_write(self) -> None:
        """Reserve SQLite's writer before checking live security and business state."""
        self._connection.execute(
            "UPDATE security_state SET value = value WHERE name = 'role_matrix'"
        )

    def grants(self, user_id: int) -> dict[str, set[str]]:
        """Return the stored permission codes grouped by assigned role."""
        result: dict[str, set[str]] = {}
        for role, code in self._connection.execute(
            """
            SELECT r.name, p.code FROM user_roles AS ur
            JOIN roles AS r ON r.id = ur.role_id
            LEFT JOIN role_permissions AS rp ON rp.role_id = r.id
            LEFT JOIN permissions AS p ON p.id = rp.permission_id
            WHERE ur.user_id = ?
            """,
            (user_id,),
        ):
            permissions = result.setdefault(role, set())
            if code is not None:
                permissions.add(code)
        return result

    def owner(self, kind: str, record_id: int) -> int | None:
        """Resolve the owner of an active academic record through its active parents."""
        if type(record_id) is not int or not 1 <= record_id < 2**63:
            return None
        statement = _OWNERS.get(kind)
        if statement is None:
            return None
        row = self._connection.execute(statement, (record_id,)).fetchone()
        return row[0] if row else None

    def course_ids(self, user_id: int) -> list[int]:
        """List active course IDs for an already authorized account."""
        return [
            row[0]
            for row in self._connection.execute(
                "SELECT course_id FROM courses WHERE owner_id = ? AND deleted_at IS NULL",
                (user_id,),
            )
        ]

    def assign_roles(self, user_id: int, roles: Set[str]) -> None:
        """Replace the roles for a target already checked by the administration service."""
        if any(
            self._connection.execute("SELECT id FROM roles WHERE name = ?", (role,)).fetchone()
            is None
            for role in roles
        ):
            raise PersistenceError("The approved role catalog is incomplete.")
        self._connection.execute("DELETE FROM user_roles WHERE user_id = ?", (user_id,))
        self._connection.executemany(
            "INSERT INTO user_roles (user_id, role_id) SELECT ?, id FROM roles WHERE name = ?",
            ((user_id, role) for role in sorted(roles)),
        )

    def is_assigned(self, adviser_id: int, learner_id: int) -> bool:
        """Check for an assignment to a currently active learner."""
        return type(learner_id) is int and any(
            user_id == learner_id for user_id, _ in self.assigned_learners(adviser_id)
        )

    def assigned_learners(self, adviser_id: int) -> list[tuple[int, str]]:
        """Return assignments to active accounts with access to their academic records."""
        return self._connection.execute(
            """
            SELECT u.id, u.username FROM adviser_assignments AS a
            JOIN users AS u ON u.id = a.learner_id
            JOIN user_roles AS ur ON ur.user_id = u.id JOIN roles AS r ON r.id = ur.role_id
            WHERE a.adviser_id = ? AND u.is_active = 1 AND r.name IN ('Student', 'Administrator')
            ORDER BY u.username COLLATE NOCASE, u.id
            """,
            (adviser_id,),
        ).fetchall()

    def assign_adviser(self, adviser_id: int, learner_id: int) -> None:
        """Record an assignment checked by the administration service."""
        self._connection.execute(
            "INSERT OR IGNORE INTO adviser_assignments (adviser_id, learner_id) VALUES (?, ?)",
            (adviser_id, learner_id),
        )

    def unassign_adviser(self, adviser_id: int, learner_id: int) -> bool:
        """Remove an adviser assignment checked by the administration service."""
        return (
            self._connection.execute(
                "DELETE FROM adviser_assignments WHERE adviser_id = ? AND learner_id = ?",
                (adviser_id, learner_id),
            ).rowcount
            == 1
        )

    def revoke_sessions(self, user_id: int) -> None:
        """Invalidate existing sessions when an account loses an assigned role."""
        self._connection.execute("DELETE FROM desktop_sessions WHERE user_id = ?", (user_id,))

    def active_admin_count(self) -> int:
        """Count active accounts holding the Administrator role."""
        return self._connection.execute(
            """
            SELECT COUNT(*) FROM users AS u JOIN user_roles AS ur ON ur.user_id = u.id
            JOIN roles AS r ON r.id = ur.role_id WHERE u.is_active = 1 AND r.name = ?
            """,
            ("Administrator",),
        ).fetchone()[0]

    def submission_owner(self, submission_id: int) -> int | None:
        """Resolve the author of a submitted plan."""
        if type(submission_id) is not int or not 1 <= submission_id < 2**63:
            return None
        row = self._connection.execute(
            "SELECT author_id FROM plan_submissions WHERE submission_id = ?", (submission_id,)
        ).fetchone()
        return row[0] if row else None

    def review(self, submission_id: int, reviewer: int, decision: str, reviewed_at: str) -> bool:
        """Record a decision once for an already authorized submitted plan."""
        return (
            self._connection.execute(
                """
            UPDATE plan_submissions SET reviewer_id = ?, decision = ?, reviewed_at = ?
            WHERE submission_id = ? AND reviewer_id IS NULL
            """,
                (reviewer, decision, reviewed_at, submission_id),
            ).rowcount
            == 1
        )
