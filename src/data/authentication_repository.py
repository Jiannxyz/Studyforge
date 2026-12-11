"""SQLite operations for credentials, throttling, and opaque desktop sessions."""

import sqlite3
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AccountCredentials:
    """Credential data reserved for authentication services."""

    user_id: int
    password_hash: str = field(repr=False)
    is_active: bool


class AuthenticationRepository:
    """Read and write authentication state in a caller-managed transaction."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Bind credential and session reads and writes to the caller's transaction."""
        self._connection = connection

    def credentials_for_username(self, username: str) -> AccountCredentials | None:
        """Get credential data using the database's username matching rule."""
        row = self._connection.execute(
            "SELECT id, password_hash, is_active FROM users WHERE username = ?", (username,)
        ).fetchone()
        return AccountCredentials(row[0], row[1], bool(row[2])) if row is not None else None

    def session_credentials(self, digest: bytes, now: int) -> AccountCredentials | None:
        """Get credential data for a current session on an active account."""
        row = self._connection.execute(
            """
            SELECT u.id, u.password_hash, u.is_active
            FROM desktop_sessions AS s JOIN users AS u ON u.id = s.user_id
            WHERE s.token_digest = ? AND s.expires_at > ? AND u.is_active = 1
            """,
            (digest, now),
        ).fetchone()
        return AccountCredentials(row[0], row[1], bool(row[2])) if row is not None else None

    def attempts(self, bucket: int, now: int) -> tuple[int, int] | None:
        """Return the failed-attempt count and reset time for a live throttle bucket."""
        return self._connection.execute(
            "SELECT failures, reset_at FROM sign_in_attempts WHERE bucket = ? AND reset_at > ?",
            (bucket, now),
        ).fetchone()

    def record_attempts(self, bucket: int, failures: int, reset_at: int) -> None:
        """Store current failure state for the account or shared unknown-account bucket."""
        self._connection.execute(
            """
            INSERT INTO sign_in_attempts (bucket, failures, reset_at) VALUES (?, ?, ?)
            ON CONFLICT (bucket) DO UPDATE SET failures = excluded.failures,
                reset_at = excluded.reset_at
            """,
            (bucket, failures, reset_at),
        )

    def clear_attempts(self, bucket: int) -> None:
        """Clear the failed-attempt count for a verified account."""
        self._connection.execute("DELETE FROM sign_in_attempts WHERE bucket = ?", (bucket,))

    def add_session(self, digest: bytes, user_id: int, expires_at: int, now: int) -> None:
        """Store a token digest and discard expired session rows."""
        self._connection.execute("DELETE FROM desktop_sessions WHERE expires_at <= ?", (now,))
        self._connection.execute(
            "INSERT INTO desktop_sessions (token_digest, user_id, expires_at) VALUES (?, ?, ?)",
            (digest, user_id, expires_at),
        )

    def remove_session(self, digest: bytes) -> int | None:
        """Revoke one session and return its account ID if it existed."""
        row = self._connection.execute(
            "DELETE FROM desktop_sessions WHERE token_digest = ? RETURNING user_id", (digest,)
        ).fetchone()
        return row[0] if row is not None else None
