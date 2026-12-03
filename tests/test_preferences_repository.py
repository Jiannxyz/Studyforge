"""Test preferences storage using fictional account rows and temporary SQLite files."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from data import db
from data.repositories import CourseRepository, PreferencesRepository
from data.sqlite_connection import sqlite_transaction
from services.academic_contracts import (
    CourseDraft,
    PreferencesInput,
    PreferencesView,
    StudyPreferences,
)
from services.application_errors import PersistenceError, ValidationError


@pytest.fixture
def database(tmp_path):
    path = db.initialize_database(tmp_path / "preferences.db")
    with sqlite_transaction(path) as connection:
        ids = []
        for name in ("sample-one", "sample-two"):
            ids.append(
                connection.execute(
                    """INSERT INTO users (username, password_hash, display_name, is_active)
                       VALUES (?, ?, ?, ?)""",
                    (name, "fixture-marker", name, 1),
                ).lastrowid
            )
    return path, *ids


def test_defaults_and_missing_rows_are_read_without_creating_preferences(database):
    path, owner_id, _ = database
    assert PreferencesView().daily_budget_minutes == 120
    assert PreferencesView().theme == "system"
    with sqlite_transaction(path) as connection:
        assert PreferencesRepository(connection).get(owner_id) is None
        assert connection.execute("SELECT COUNT(*) FROM study_preferences").fetchone() == (0,)


def test_insert_then_update_keeps_one_row_and_other_values(database):
    path, first, second = database
    with sqlite_transaction(path) as connection:
        preferences = PreferencesRepository(connection)
        assert preferences.save(first, PreferencesInput(0, "dark")) == StudyPreferences(
            owner_id=first, daily_budget_minutes=0, theme="dark"
        )
        independent = preferences.save(second, PreferencesInput(15, "system"))
        updated = preferences.save(first, PreferencesInput(1440, "light"))
        assert (
            preferences.get(first)
            == updated
            == StudyPreferences(owner_id=first, daily_budget_minutes=1440, theme="light")
        )
        assert preferences.get(second) == independent
        assert connection.execute("SELECT COUNT(*) FROM study_preferences").fetchone() == (2,)
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO study_preferences (owner_id) VALUES (?)", (first,))
        with pytest.raises(PersistenceError, match="could not be saved"):
            preferences.save(max(first, second) + 1, PreferencesInput())
        with pytest.raises(ValidationError, match="preference owner ID"):
            preferences.get(True)
        assert preferences.get(first) == updated


@pytest.mark.parametrize("minutes", [-1, 1441, 2.5, True, "60"])
def test_rejects_invalid_daily_budgets(minutes):
    with pytest.raises(ValidationError, match="daily budget"):
        PreferencesInput(daily_budget_minutes=minutes)


@pytest.mark.parametrize("theme", ["sepia", "DARK", "", None])
def test_rejects_invalid_themes(theme):
    with pytest.raises(ValidationError, match="theme"):
        PreferencesInput(theme=theme)


def test_fresh_process_reopens_preferences_after_initializing_existing_database(database):
    path, owner_id, _ = database
    with sqlite_transaction(path) as connection:
        course = CourseRepository(connection).create(
            owner_id, CourseDraft(code="SAMPLE-101", name="Sample Course")
        )
        PreferencesRepository(connection).save(owner_id, PreferencesInput(75, "dark"))

    script = """
import sys
from pathlib import Path
from data.db import initialize_database
from data.repositories import CourseRepository, PreferencesRepository
from data.sqlite_connection import sqlite_transaction

path = initialize_database(Path(sys.argv[1]))
with sqlite_transaction(path) as connection:
    preferences = PreferencesRepository(connection).get(int(sys.argv[2]))
    course = CourseRepository(connection).get(int(sys.argv[3]))
    assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
    print(preferences.owner_id, preferences.daily_budget_minutes, preferences.theme, course.code)
"""
    source = Path(db.__file__).resolve().parents[1]
    child = subprocess.run(
        [sys.executable, "-B", "-c", script, str(path), str(owner_id), str(course.course_id)],
        env={**os.environ, "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    assert child.stdout.strip() == f"{owner_id} 75 dark SAMPLE-101"
