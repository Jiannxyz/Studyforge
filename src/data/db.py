"""Initialize StudyForge's database using application-owned SQL files."""

import sqlite3
from pathlib import Path

from data.paths import database_path
from data.sqlite_connection import apply_schema, sqlite_transaction
from services.application_errors import PersistenceError

_IDENTITY_SCHEMA = Path(__file__).with_name("identity_schema.sql")
_COURSE_SCHEMA = Path(__file__).with_name("schema.sql")


def initialize_database(
    database: Path | None = None, *, identity_schema: Path = _IDENTITY_SCHEMA
) -> Path:
    """Initialize both schemas and return the file path for application services.

    The caller decides when initialization is allowed. If no database path is
    supplied, use StudyForge's user-data path. Supply application-owned SQL
    scripts without transaction-control statements.
    """
    if not identity_schema.is_file():
        raise PersistenceError("The StudyForge identity schema file is missing.")
    if not _COURSE_SCHEMA.is_file():
        raise PersistenceError("The StudyForge course schema file is missing.")

    try:
        if not identity_schema.read_text(encoding="utf-8").strip():
            raise PersistenceError("The StudyForge identity schema file is empty.")
        path = database_path() if database is None else database
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite_transaction(path) as connection:
            apply_schema(connection, identity_schema)
            _verify_account_key(connection)
            apply_schema(connection, _COURSE_SCHEMA)
    except (OSError, ValueError, sqlite3.Error) as error:
        raise PersistenceError("The StudyForge database could not be initialized.") from error
    return path


def _verify_account_key(connection: sqlite3.Connection) -> None:
    """Require the integer user ID referenced by the academic schema."""
    primary_key = [
        (column[1].casefold(), column[2].upper())
        for column in connection.execute("PRAGMA main.table_info(users)")
        if column[5]
    ]
    if primary_key != [("id", "INTEGER")]:
        raise PersistenceError("The identity schema is incompatible with Course storage.")
