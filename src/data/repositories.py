"""SQLite persistence for course, topic, and assessment business records."""

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import date

from data.course_mapping import course_view_from_row
from services.academic_contracts import (
    AssessmentResultDraft,
    AssessmentResultView,
    CourseDraft,
    CourseView,
    TopicDraft,
    TopicRecord,
)
from services.academic_workflow import validate_assessment_date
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


_ACTIVE_ASSESSMENT_RESULTS = """
    SELECT r.result_id, r.topic_id, r.assessment_name, r.attempt_no,
           r.attempted_on, r.score_percent
    FROM assessment_results AS r
    JOIN topics AS t ON t.topic_id = r.topic_id
    JOIN courses AS c ON c.course_id = t.course_id
    WHERE r.deleted_at IS NULL AND t.deleted_at IS NULL AND c.deleted_at IS NULL
"""


def _assessment_from_row(row: sqlite3.Row) -> AssessmentResultView:
    try:
        return AssessmentResultView(
            result_id=row["result_id"],
            topic_id=row["topic_id"],
            assessment_name=row["assessment_name"],
            attempt_no=row["attempt_no"],
            attempted_on=date.fromisoformat(row["attempted_on"]),
            score_percent=row["score_percent"],
        )
    except (IndexError, TypeError, ValueError) as error:
        raise PersistenceError("The saved assessment result could not be read.") from error


def _assessment_values(draft: AssessmentResultDraft, as_of: date) -> tuple[object, ...]:
    validate_assessment_date(draft, as_of=as_of)
    _validate_id(draft.attempt_no, "attempt number")
    return (
        draft.assessment_name,
        draft.assessment_name.casefold(),
        draft.attempt_no,
        draft.attempted_on.isoformat(),
        draft.score_percent,
    )


class AssessmentResultRepository:
    """Persist assessment attempts for IDs supplied by the application service.

    The name key indexes the trimmed, case-folded draft name. Deletion and
    restoration integrate through ``deleted_at`` and the service's atomic undo
    workflow. Restoration must satisfy the active parent and attempt rules.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        _require_transaction(connection, "assessment result")
        self._connection = connection

    def create(
        self, topic_id: int, draft: AssessmentResultDraft, *, as_of: date
    ) -> AssessmentResultView:
        """Store a new attempt for an active topic using the service's local date."""
        _validate_id(topic_id, "topic ID")
        result = self._write(
            """
            INSERT INTO assessment_results (
                topic_id, assessment_name, assessment_name_key, attempt_no, attempted_on,
                score_percent
            )
            SELECT t.topic_id, ?, ?, ?, ?, ?
            FROM topics AS t JOIN courses AS c ON c.course_id = t.course_id
            WHERE t.topic_id = ? AND t.deleted_at IS NULL AND c.deleted_at IS NULL
            RETURNING result_id, topic_id, assessment_name, attempt_no, attempted_on, score_percent
            """,
            (*_assessment_values(draft, as_of), topic_id),
        )
        if result is None:
            raise NotFoundError("The topic is unavailable.")
        return result

    def get(self, result_id: int) -> AssessmentResultView | None:
        """Return the active attempt for this ID, if its academic parents are active."""
        _validate_id(result_id, "assessment result ID")
        rows = self._read(_ACTIVE_ASSESSMENT_RESULTS + " AND r.result_id = ?", result_id)
        return rows[0] if rows else None

    def list(self, topic_id: int, search: str = "") -> list[AssessmentResultView]:
        """Return matching attempts ordered by attempt date and then result ID."""
        _validate_id(topic_id, "topic ID")
        rows = self._read(
            _ACTIVE_ASSESSMENT_RESULTS + " AND r.topic_id = ? ORDER BY r.attempted_on, r.result_id",
            topic_id,
        )
        query = search.strip().casefold()
        return [row for row in rows if query in row.assessment_name.casefold()]

    def update(
        self, result_id: int, draft: AssessmentResultDraft, *, as_of: date
    ) -> AssessmentResultView | None:
        """Correct one active attempt while preserving its result ID and topic."""
        _validate_id(result_id, "assessment result ID")
        return self._write(
            """
            UPDATE assessment_results
            SET assessment_name = ?, assessment_name_key = ?, attempt_no = ?,
                attempted_on = ?, score_percent = ?
            WHERE result_id = ? AND deleted_at IS NULL AND EXISTS (
                SELECT 1 FROM topics AS t JOIN courses AS c ON c.course_id = t.course_id
                WHERE t.topic_id = assessment_results.topic_id
                    AND t.deleted_at IS NULL AND c.deleted_at IS NULL
            )
            RETURNING result_id, topic_id, assessment_name, attempt_no, attempted_on, score_percent
            """,
            (*_assessment_values(draft, as_of), result_id),
        )

    def score_history(self, topic_id: int) -> tuple[float, ...]:
        """Return the ordered active scores, or an empty tuple before any assessment."""
        return tuple(row.score_percent for row in self.list(topic_id))

    def _read(self, statement: str, value: int) -> list[AssessmentResultView]:
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                return [_assessment_from_row(row) for row in cursor.execute(statement, (value,))]
        except sqlite3.Error as error:
            raise PersistenceError("The assessment results could not be read.") from error

    def _write(self, statement: str, parameters: tuple[object, ...]) -> AssessmentResultView | None:
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                row = cursor.execute(statement, parameters).fetchone()
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise ConflictError(
                    "An active assessment with that name and attempt number already exists."
                ) from error
            raise PersistenceError("The assessment result could not be saved.") from error
        except sqlite3.Error as error:
            raise PersistenceError("The assessment result could not be saved.") from error
        return _assessment_from_row(row) if row is not None else None
