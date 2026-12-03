"""Connection and transaction lifecycle for a caller-selected SQLite file."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def sqlite_transaction(database: Path) -> Iterator[sqlite3.Connection]:
    """Open one transaction, committing on success or rolling back on failure.

    SQLite can create the requested file. The caller owns first-run decisions,
    schema initialization, and translation of SQLite errors for the user.
    """
    with closing(sqlite3.connect(database, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.autocommit = False
        with connection:
            yield connection
