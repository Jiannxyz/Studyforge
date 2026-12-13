"""Persistence for account administration and installation state."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class StoredAccount:
    """Account information with its stored display-name representation."""

    user_id: int
    username: str
    stored_name: str = field(repr=False)
    is_active: bool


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
        """Bind account persistence to the caller's transaction."""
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

    def student_registration_enabled(self) -> bool:
        """Read the public registration policy after checking the first-run marker."""
        return (
            self.state("first_administrator_created") == "1"
            and self.state("student_registration_enabled") == "1"
        )

    def set_student_registration(self, enabled: bool) -> None:
        """Persist the installation's Student registration setting."""
        self._connection.execute(
            """
            INSERT INTO security_state (name, value) VALUES ('student_registration_enabled', ?)
            ON CONFLICT (name) DO UPDATE SET value = excluded.value
            """,
            ("1" if enabled else "0",),
        )

    def consume_student_registration_attempt(self, now: int, limit: int, window: int) -> bool:
        """Reserve an attempt while the caller holds the installation's write transaction."""
        row = self._connection.execute(
            "SELECT attempts, reset_at FROM student_registration_attempts WHERE id = 1"
        ).fetchone()
        attempts, reset_at = row if row and row[1] > now else (0, now + window)
        if attempts >= limit:
            return False
        self._connection.execute(
            """
            INSERT INTO student_registration_attempts (id, attempts, reset_at) VALUES (1, ?, ?)
            ON CONFLICT (id) DO UPDATE
            SET attempts = excluded.attempts, reset_at = excluded.reset_at
            """,
            (attempts + 1, reset_at),
        )
        return True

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

    def legacy_names(self) -> list[tuple[int, str]]:
        """Find names stored before confidential-field encryption was introduced."""
        return self._connection.execute(
            "SELECT id, display_name FROM users WHERE display_name NOT LIKE 'fernet:%'"
        ).fetchall()

    def scrub_replaced_names(self) -> None:
        """Have SQLite erase the cells replaced during the plaintext-name migration."""
        self._connection.execute("PRAGMA secure_delete = ON")

    def list_accounts(self) -> list[StoredAccount]:
        """Return account rows ordered by login name and stable ID."""
        return [
            StoredAccount(user_id, username, name, bool(active))
            for user_id, username, name, active in self._connection.execute(
                "SELECT id, username, display_name, is_active FROM users ORDER BY username, id"
            )
        ]

    def get_account(self, user_id: int) -> StoredAccount | None:
        """Return the row for a valid account ID."""
        if type(user_id) is not int or not 1 <= user_id < 2**63:
            return None
        row = self._connection.execute(
            "SELECT id, username, display_name, is_active FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return StoredAccount(row[0], row[1], row[2], bool(row[3])) if row else None

    def set_display_name(self, user_id: int, encrypted_name: str) -> None:
        """Update the encrypted display name while preserving the login name and ID."""
        self._connection.execute(
            """
            UPDATE users SET display_name = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = ?
            """,
            (encrypted_name, user_id),
        )

    def profile_picture(self, user_id: int) -> bytes | None:
        """Read the encrypted picture for the account resolved by the service."""
        row = self._connection.execute(
            "SELECT protected_picture FROM account_profile_pictures WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return row[0] if row else None

    def set_profile_picture(self, user_id: int, protected_picture: bytes) -> None:
        """Place or replace the account's encrypted picture atomically."""
        self._connection.execute(
            """
            INSERT INTO account_profile_pictures (user_id, protected_picture)
            VALUES (?, ?)
            ON CONFLICT (user_id) DO UPDATE SET protected_picture = excluded.protected_picture
            """,
            (user_id, protected_picture),
        )

    def remove_profile_picture(self, user_id: int) -> None:
        """Remove the picture for the account resolved by the service."""
        self._connection.execute(
            "DELETE FROM account_profile_pictures WHERE user_id = ?", (user_id,)
        )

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
