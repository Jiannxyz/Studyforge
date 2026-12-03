"""SQLite persistence for Course and Topic business records."""

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import date

from data.course_mapping import course_view_from_row
from services.academic_contracts import CourseDraft, CourseView, TopicDraft, TopicRecord
from services.application_errors import (
    ConflictError,
    NotFoundError,
    PersistenceError,
    ValidationError,
)


def _validate_id(value: int, name: str) -> None:
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValidationError(f"Enter a valid {name}.")


def _require_transaction(connection: sqlite3.Connection, resource: str) -> None:
    if connection.autocommit is not False or not connection.in_transaction:
        raise PersistenceError(f"Open a managed database transaction before using {resource}s.")
    with closing(connection.cursor()) as cursor:
        cursor.row_factory = sqlite3.Row
        foreign_keys = cursor.execute("PRAGMA foreign_keys").fetchone()
    if foreign_keys is None or foreign_keys[0] != 1:
        raise PersistenceError(f"The {resource} database requires foreign keys to be enabled.")


class CourseRepository:
    """Persist Course rows within a caller-managed SQLite transaction.

    The application service supplies the owner and course IDs after resolving
    access. The repository handles storage and active-record filtering.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        _require_transaction(connection, "course")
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


def _topic_from_row(row: sqlite3.Row) -> TopicRecord:
    try:
        assessment_date = row["next_assessment_on"]
        return TopicRecord(
            topic_id=row["topic_id"],
            course_id=row["course_id"],
            title=row["title"],
            difficulty=row["difficulty"],
            next_assessment_on=date.fromisoformat(assessment_date)
            if assessment_date is not None
            else None,
        )
    except (IndexError, TypeError, ValueError) as error:
        raise PersistenceError("The saved topic could not be read.") from error


def _assessment_date_text(draft: TopicDraft) -> str | None:
    deadline = draft.next_assessment_on
    return deadline.isoformat() if deadline is not None else None


class TopicRepository:
    """Persist Topic records for IDs or a course supplied by the application service.

    Soft deletion and restoration also need assessment and study-session
    dependency checks and a persistent undo receipt from the service.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        _require_transaction(connection, "topic")
        self._connection = connection

    def create(self, course_id: int, draft: TopicDraft) -> TopicRecord:
        """Insert a topic into an active course and return its stored record."""
        _validate_id(course_id, "course ID")
        topic = self._write(
            """
            INSERT INTO topics (course_id, title, difficulty, next_assessment_on)
            SELECT course_id, ?, ?, ?
            FROM courses
            WHERE course_id = ? AND deleted_at IS NULL
            RETURNING topic_id, course_id, title, difficulty, next_assessment_on
            """,
            (draft.title, draft.difficulty, _assessment_date_text(draft), course_id),
        )
        if topic is None:
            raise NotFoundError("The course is unavailable.")
        return topic

    def get(self, topic_id: int) -> TopicRecord | None:
        """Return the active topic for this ID, if its course is also active."""
        _validate_id(topic_id, "topic ID")
        rows = self._read(
            """
            SELECT topics.topic_id, topics.course_id, topics.title, topics.difficulty,
                   topics.next_assessment_on
            FROM topics JOIN courses ON courses.course_id = topics.course_id
            WHERE topics.topic_id = ? AND topics.deleted_at IS NULL
                AND courses.deleted_at IS NULL
            """,
            (topic_id,),
        )
        return rows[0] if rows else None

    def list(self, course_id: int, search: str = "") -> list[TopicRecord]:
        """Search active topics in the supplied course, ordered by title then ID."""
        _validate_id(course_id, "course ID")
        topics = self._read(
            """
            SELECT topics.topic_id, topics.course_id, topics.title, topics.difficulty,
                   topics.next_assessment_on
            FROM topics JOIN courses ON courses.course_id = topics.course_id
            WHERE topics.course_id = ? AND topics.deleted_at IS NULL
                AND courses.deleted_at IS NULL
            """,
            (course_id,),
        )
        query = search.strip().casefold()
        matches = (topic for topic in topics if query in topic.title.casefold())
        return sorted(matches, key=lambda topic: (topic.title.casefold(), topic.topic_id))

    def update(self, topic_id: int, draft: TopicDraft) -> TopicRecord | None:
        """Update the editable fields, preserving the stored course and topic IDs."""
        _validate_id(topic_id, "topic ID")
        return self._write(
            """
            UPDATE topics
            SET title = ?, difficulty = ?, next_assessment_on = ?
            WHERE topic_id = ? AND deleted_at IS NULL AND EXISTS (
                SELECT 1 FROM courses
                WHERE courses.course_id = topics.course_id AND courses.deleted_at IS NULL
            )
            RETURNING topic_id, course_id, title, difficulty, next_assessment_on
            """,
            (draft.title, draft.difficulty, _assessment_date_text(draft), topic_id),
        )

    def _read(self, statement: str, parameters: tuple[object, ...]) -> list[TopicRecord]:
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                return [_topic_from_row(row) for row in cursor.execute(statement, parameters)]
        except sqlite3.Error as error:
            raise PersistenceError("The topics could not be read.") from error

    def _write(self, statement: str, parameters: tuple[object, ...]) -> TopicRecord | None:
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                row = cursor.execute(statement, parameters).fetchone()
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise ConflictError(
                    "An active topic with that title already exists in this course."
                ) from error
            raise PersistenceError("The topic could not be saved.") from error
        except sqlite3.Error as error:
            raise PersistenceError("The topic could not be saved.") from error
        return _topic_from_row(row) if row is not None else None
