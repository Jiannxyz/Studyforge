"""Connection and transaction lifecycle for a caller-selected SQLite file."""

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

_logger = logging.getLogger("studyforge.storage")


@contextmanager
def sqlite_transaction(database: Path) -> Iterator[sqlite3.Connection]:
    """Open one transaction, committing on success or rolling back on failure.

    SQLite can create the requested file. The caller owns first-run decisions,
    schema initialization, and translation of SQLite errors for the user.
    """
    try:
        with closing(sqlite3.connect(database, autocommit=True)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.autocommit = False
            with connection:
                yield connection
    except sqlite3.IntegrityError:
        raise
    except sqlite3.DatabaseError:
        _logger.error("StudyForge could not complete a SQLite operation.")
        raise


def apply_schema(connection: sqlite3.Connection, schema_file: Path) -> None:
    """Apply a trusted application SQL file inside an existing managed transaction.

    The caller decides when initialization is allowed and passes the connection
    from `sqlite_transaction`. The file must leave transaction control to the caller.
    """
    if connection.autocommit is not False or not connection.in_transaction:
        raise ValueError("Schema loading requires an open managed SQLite transaction.")
    connection.executescript(schema_file.read_text(encoding="utf-8"))
