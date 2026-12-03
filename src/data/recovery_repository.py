"""Copy and verify SQLite data for offline recovery."""

import sqlite3
from contextlib import closing
from pathlib import Path

from services.application_errors import PersistenceError


def copy_database(connection: sqlite3.Connection, destination: Path) -> None:
    """Copy the active read snapshot using SQLite's backup API."""
    with closing(sqlite3.connect(destination)) as copy:
        connection.backup(copy)


def validate_database(connection: sqlite3.Connection) -> None:
    """Require a structurally sound database with no broken foreign keys."""
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise PersistenceError("The backup database failed its integrity check.")
    if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise PersistenceError("The backup database has broken references.")


def revoke_restored_sessions(connection: sqlite3.Connection) -> None:
    """Require fresh sign-in after recovering a snapshot."""
    connection.execute("DELETE FROM desktop_sessions")
