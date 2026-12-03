"""Check ordinary Course persistence using fictional records and temporary SQLite files."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from data.db import initialize_database
from data.repositories import CourseRepository
from data.sqlite_connection import sqlite_transaction
from services.academic_contracts import CourseDraft
from services.application_errors import ConflictError, ValidationError


@pytest.fixture
def course_database(tmp_path):
    path = initialize_database(tmp_path / "courses.db")
    with sqlite_transaction(path) as connection:
        owner_id = connection.execute(
            """INSERT INTO users (username, password_hash, display_name, is_active)
               VALUES (?, ?, ?, ?)""",
            ("sample-student", "fixture-marker", "Sample Student", 1),
        ).lastrowid
    return path, owner_id


def test_fresh_process_reopens_course_and_finds_original_id_by_code_and_name(course_database):
    path, owner_id = course_database
    with sqlite_transaction(path) as connection:
        courses = CourseRepository(connection)
        course = courses.create(
            owner_id, CourseDraft(code=" SAMPLE-101 ", name=" Retrieval Practice ")
        )
        assert course.course_id > 0
        assert course.code == "SAMPLE-101" and course.name == "Retrieval Practice"
        assert courses.get(course.course_id) == course

    script = """
import sys
from pathlib import Path
from data.db import initialize_database
from data.repositories import CourseRepository
from data.sqlite_connection import sqlite_transaction

path = initialize_database(Path(sys.argv[1]))
course_id = int(sys.argv[2])
with sqlite_transaction(path) as connection:
    courses = CourseRepository(connection)
    by_code = courses.list([course_id], " sample-101 ")
    by_name = courses.list([course_id], "retrieval practice")
    assert len(by_code) == len(by_name) == 1
    assert by_code[0] == by_name[0] == courses.get(course_id)
    assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
    print(by_code[0].course_id, by_name[0].course_id)
"""
    source = Path(__file__).resolve().parents[1] / "src"
    child = subprocess.run(
        [sys.executable, "-B", "-c", script, str(path), str(course.course_id)],
        env={**os.environ, "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    assert child.stdout.strip() == f"{course.course_id} {course.course_id}"


def test_update_preserves_course_identity_and_changes_searchable_fields(course_database):
    path, owner_id = course_database
    with sqlite_transaction(path) as connection:
        courses = CourseRepository(connection)
        original = courses.create(owner_id, CourseDraft(code="OLD-101", name="Sample course"))
        edited = courses.update(
            original.course_id,
            CourseDraft(code=" NEW-101 ", name=" Updated course ", description="Example"),
        )
        assert edited.course_id == original.course_id
        assert (edited.code, edited.name, edited.description) == (
            "NEW-101",
            "Updated course",
            "Example",
        )
        assert courses.get(original.course_id) == edited
        assert courses.list([original.course_id], "old-101") == []
        assert courses.list([original.course_id], "updated") == [edited]
        assert courses.list([original.course_id], "new-101") == [edited]
        assert connection.execute(
            "SELECT owner_id FROM courses WHERE course_id = ?", (original.course_id,)
        ).fetchone() == (owner_id,)


def test_update_rejects_duplicate_code_and_hides_unavailable_rows(course_database):
    path, owner_id = course_database
    with sqlite_transaction(path) as connection:
        courses = CourseRepository(connection)
        first = courses.create(owner_id, CourseDraft(code="FIRST", name="First course"))
        second = courses.create(owner_id, CourseDraft(code="SECOND", name="Second course"))
        conflicting = CourseDraft(code=" first ", name="Updated second course")
        with pytest.raises(ConflictError, match="active course with that code"):
            courses.update(second.course_id, conflicting)
        assert courses.get(second.course_id) == second

        assert courses.update(second.course_id + 1, conflicting) is None
        with pytest.raises(ValidationError, match="course ID"):
            courses.update(True, conflicting)

        connection.execute(
            "UPDATE courses SET deleted_at = ? WHERE course_id = ?",
            ("2026-12-04T00:00:00Z", first.course_id),
        )
        assert courses.update(first.course_id, conflicting) is None
        assert courses.get(first.course_id) is None
        assert courses.update(second.course_id, conflicting).course_id == second.course_id
