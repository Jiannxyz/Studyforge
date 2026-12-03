"""SQLite persistence for Course business records."""

import sqlite3
from collections.abc import Iterable
from contextlib import closing

from data.course_mapping import course_view_from_row
from services.academic_contracts import CourseDraft, CourseView
from services.application_errors import ConflictError, PersistenceError, ValidationError


def _validate_id(value: int, name: str) -> None:
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValidationError(f"Enter a valid {name}.")


class CourseRepository:
    """Persist Course rows within a caller-managed SQLite transaction.

    The application service supplies the owner and course IDs after resolving
    access. The repository handles storage and active-record filtering.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        if connection.autocommit is not False or not connection.in_transaction:
            raise PersistenceError("Open a managed database transaction before using courses.")
        with closing(connection.cursor()) as cursor:
            cursor.row_factory = sqlite3.Row
            foreign_keys = cursor.execute("PRAGMA foreign_keys").fetchone()
        if foreign_keys is None or foreign_keys[0] != 1:
            raise PersistenceError("The course database requires foreign keys to be enabled.")
        self._connection = connection

    def create(self, owner_id: int, draft: CourseDraft) -> CourseView:
        """Insert a course for the supplied owner and return its SQLite-generated ID."""
        _validate_id(owner_id, "course owner ID")
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                row = cursor.execute(
                    """
                    INSERT INTO courses (owner_id, code, name, description)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT (owner_id, code) WHERE deleted_at IS NULL DO NOTHING
                    RETURNING course_id, code, name, description
                    """,
                    (owner_id, draft.code, draft.name, draft.description),
                ).fetchone()
        except sqlite3.Error as error:
            raise PersistenceError("The course could not be saved.") from error
        if row is None:
            raise ConflictError("An active course with that code already exists.")
        return course_view_from_row(row)

    def get(self, course_id: int) -> CourseView | None:
        """Read an active course by its ID or return None when unavailable."""
        _validate_id(course_id, "course ID")
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                row = cursor.execute(
                    """
                    SELECT course_id, code, name, description
                    FROM courses
                    WHERE course_id = ? AND deleted_at IS NULL
                    """,
                    (course_id,),
                ).fetchone()
        except sqlite3.Error as error:
            raise PersistenceError("The course could not be read.") from error
        return course_view_from_row(row) if row is not None else None

    def list(self, course_ids: Iterable[int], search: str = "") -> list[CourseView]:
        """Search the supplied active course selection by code or name."""
        query = search.strip().casefold()
        matches = []
        for course_id in dict.fromkeys(course_ids):
            course = self.get(course_id)
            if course is not None and (
                query in course.code.casefold() or query in course.name.casefold()
            ):
                matches.append(course)
        return sorted(matches, key=lambda course: (course.code.casefold(), course.course_id))
