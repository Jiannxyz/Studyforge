"""Ordinary lifecycle checks using temporary SQLite files."""

import sqlite3

import pytest

from data.sqlite_connection import sqlite_transaction


def test_foreign_keys_are_enabled_for_each_connection(tmp_path):
    database = tmp_path / "fixture.db"
    for _ in range(2):
        with sqlite_transaction(database) as connection:
            assert connection.execute("PRAGMA foreign_keys").fetchone() == (1,)


def test_committed_data_survives_reopen_and_connections_close(tmp_path):
    database = tmp_path / "fixture.db"
    with sqlite_transaction(database) as connection:
        connection.execute("CREATE TABLE sample (label TEXT NOT NULL)")
        connection.execute("INSERT INTO sample VALUES (?)", ("example",))

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")

    with sqlite_transaction(database) as reopened:
        assert reopened.execute("SELECT label FROM sample").fetchall() == [("example",)]


def test_failed_transaction_rolls_back_and_closes_connection(tmp_path):
    database = tmp_path / "fixture.db"
    with sqlite_transaction(database) as connection:
        connection.execute("CREATE TABLE sample (label TEXT NOT NULL)")

    with pytest.raises(sqlite3.IntegrityError):
        with sqlite_transaction(database) as connection:
            connection.execute("INSERT INTO sample VALUES (?)", ("uncommitted",))
            connection.execute("INSERT INTO sample VALUES (NULL)")

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")

    with sqlite_transaction(database) as reopened:
        assert reopened.execute("SELECT label FROM sample").fetchall() == []


def test_open_failure_is_reported_before_yielding_connection(tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        with sqlite_transaction(tmp_path / "missing" / "fixture.db"):
            pytest.fail("Unexpectedly opened an unusable path")
