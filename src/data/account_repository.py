"""Persistence for account administration and installation state."""

import sqlite3
from contextlib import closing
from pathlib import Path


def existing_key_binding(database: Path) -> str | None:
    """Read a configured database's key binding without creating or changing the file."""
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        table = conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'security_state'"
        ).fetchone()
        return AccountRepository(conn).state("key_binding") if table else None


class AccountRepository:
    """Perform account and installation writes in a caller-managed transaction."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def state(self, name: str) -> str | None:
        """Read a stored installation setting."""
        row = self._connection.execute(
            "SELECT value FROM security_state WHERE name = ?", (name,)
        ).fetchone()
        return row[0] if row else None

    def set_once(self, name: str, value: str) -> None:
        """Store a setting on first initialization, preserving an existing value."""
        self._connection.execute(
            "INSERT OR IGNORE INTO security_state (name, value) VALUES (?, ?)", (name, value)
        )

    def has_accounts(self) -> bool:
        """Check whether any active or inactive accounts exist."""
        return self._connection.execute("SELECT id FROM users LIMIT 1").fetchone() is not None

    def encrypted_names(self) -> list[str]:
        """Read encrypted values when verifying keys against an older installation."""
        return [
            row[0]
            for row in self._connection.execute(
                "SELECT display_name FROM users WHERE display_name LIKE 'fernet:%'"
            )
        ]

    def create(self, username: str, encrypted_name: str, password_hash: str) -> int:
        """Persist an active account with validated credentials."""
        return self._connection.execute(
            """
            INSERT INTO users (username, display_name, password_hash, is_active)
            VALUES (?, ?, ?, 1) RETURNING id
            """,
            (username, encrypted_name, password_hash),
        ).fetchone()[0]

    def active(self, user_id: int) -> bool | None:
        """Return account status, or None when the target is missing."""
        if type(user_id) is not int or not 1 <= user_id < 2**63:
            return None
        row = self._connection.execute(
            "SELECT is_active FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return bool(row[0]) if row else None

    def set_active(self, user_id: int, active: bool) -> None:
        """Update account status and let the identity trigger revoke inactive sessions."""
        self._connection.execute(
            """
            UPDATE users SET is_active = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = ?
            """,
            (active, user_id),
        )

    def set_password(self, user_id: int, password_hash: str) -> None:
        """Replace a password hash and let the identity trigger revoke old sessions."""
        self._connection.execute(
            """
            UPDATE users SET password_hash = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = ?
            """,
            (password_hash, user_id),
        )
        self._connection.execute("DELETE FROM sign_in_attempts WHERE bucket = ?", (user_id,))
