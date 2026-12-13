"""SQLite persistence for academic business records."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime

from data.course_mapping import course_view_from_row
from services.academic_contracts import (
    AssessmentResultDraft,
    AssessmentResultView,
    CourseDraft,
    CourseView,
    PreferencesInput,
    SessionDraft,
    SessionStatus,
    StudyPreferences,
    StudySessionView,
    TopicDraft,
    TopicRecord,
)
from services.academic_workflow import (
    validate_assessment_date,
    validate_session_reschedule,
    validate_session_schedule,
    validate_session_transition,
)
from services.application_errors import (
    ConflictError,
    NotFoundError,
    PersistenceError,
    ValidationError,
)


def _validate_id(value: int, name: str) -> None:
    """Validate a record identifier before binding it in a query."""
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValidationError(f"Enter a valid {name}.")


def _require_transaction(connection: sqlite3.Connection, resource: str) -> None:
    """Require the caller's managed transaction for repository operations."""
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
        """Bind course persistence to the authorized transaction."""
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

    def update(self, course_id: int, draft: CourseDraft) -> CourseView | None:
        """Update the editable fields of an active course supplied by the application service."""
        _validate_id(course_id, "course ID")
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                row = cursor.execute(
                    """
                    UPDATE courses
                    SET code = ?, name = ?, description = ?
                    WHERE course_id = ? AND deleted_at IS NULL
                    RETURNING course_id, code, name, description
                    """,
                    (draft.code, draft.name, draft.description, course_id),
                ).fetchone()
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise ConflictError("An active course with that code already exists.") from error
            raise PersistenceError("The course could not be saved.") from error
        except sqlite3.Error as error:
            raise PersistenceError("The course could not be saved.") from error
        return course_view_from_row(row) if row is not None else None


def _topic_from_row(row: sqlite3.Row) -> TopicRecord:
    """Convert a topic row into the academic record type."""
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
    """Validate the calendar date and convert it to SQLite's ISO representation."""
    deadline = draft.next_assessment_on
    return deadline.isoformat() if deadline is not None else None


class TopicRepository:
    """Persist Topic records for IDs or a course supplied by the application service.

    Soft deletion and restoration also need assessment and study-session
    dependency checks and a persistent undo receipt from the service.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Bind topic persistence to the authorized transaction."""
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
        """Read one topic within the current repository transaction."""
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                return [_topic_from_row(row) for row in cursor.execute(statement, parameters)]
        except sqlite3.Error as error:
            raise PersistenceError("The topics could not be read.") from error

    def _write(self, statement: str, parameters: tuple[object, ...]) -> TopicRecord | None:
        """Persist an eligible topic change using the repository's transaction."""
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
    """Convert an assessment row into an academic attempt."""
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
    """Validate and prepare assessment fields for a parameterized write."""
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
        """Bind assessment persistence to the authorized transaction."""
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

    def create_retake(
        self, result_id: int, attempted_on: date, score_percent: float, *, as_of: date
    ) -> AssessmentResultView:
        """Append to the assessment's attempt series inside a reserved write transaction."""
        source = self.get(result_id)
        if source is None:
            raise NotFoundError("This record is unavailable.")
        try:
            with closing(self._connection.cursor()) as cursor:
                (highest,) = cursor.execute(
                    """
                    SELECT MAX(attempt_no) FROM assessment_results
                    WHERE topic_id = ? AND assessment_name_key = ?
                    """,
                    (source.topic_id, source.assessment_name.casefold()),
                ).fetchone()
        except sqlite3.Error as error:
            raise PersistenceError("The assessment results could not be read.") from error
        # Archived attempts keep their number so a later undo can restore them.
        draft = AssessmentResultDraft(
            assessment_name=source.assessment_name,
            attempted_on=attempted_on,
            score_percent=score_percent,
            attempt_no=highest + 1,
        )
        return self.create(source.topic_id, draft, as_of=as_of)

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
        """Read one assessment attempt from the current transaction."""
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                return [_assessment_from_row(row) for row in cursor.execute(statement, (value,))]
        except sqlite3.Error as error:
            raise PersistenceError("The assessment results could not be read.") from error

    def _write(self, statement: str, parameters: tuple[object, ...]) -> AssessmentResultView | None:
        """Persist a validated assessment change within the current transaction."""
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


_ACTIVE_STUDY_SESSIONS = """
    SELECT s.* FROM study_sessions AS s
    JOIN topics AS t ON t.topic_id = s.topic_id
    JOIN courses AS c ON c.course_id = t.course_id
    WHERE s.deleted_at IS NULL AND t.deleted_at IS NULL AND c.deleted_at IS NULL
"""


def _session_from_row(row: sqlite3.Row) -> StudySessionView:
    """Convert a stored session into a typed workflow record."""
    try:
        outcome = row["outcome_at"]
        return StudySessionView(
            session_id=row["session_id"],
            topic_id=row["topic_id"],
            scheduled_date=date.fromisoformat(row["scheduled_date"]),
            planned_minutes=row["planned_minutes"],
            actual_minutes=row["actual_minutes"],
            status=SessionStatus(row["status"]),
            outcome_at=datetime.fromisoformat(outcome) if outcome is not None else None,
            rescheduled_from_id=row["rescheduled_from_id"],
        )
    except (IndexError, TypeError, ValueError) as error:
        raise PersistenceError("The saved study session could not be read.") from error


class StudySessionRepository:
    """Persist study sessions in the caller's transaction for supplied academic IDs.

    Soft deletion and restoration use ``deleted_at`` in the service's undo
    transaction. The service checks active replacements before deleting a parent.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Bind session persistence to the authorized transaction."""
        _require_transaction(connection, "study session")
        self._connection = connection

    def create(self, topic_id: int, draft: SessionDraft, *, as_of: date) -> StudySessionView:
        """Store one planned session for an active topic on or after the local date."""
        _validate_id(topic_id, "topic ID")
        validate_session_schedule(draft, as_of=as_of)
        return self._insert(topic_id, draft)

    def create_many(
        self, sessions: Iterable[tuple[int, SessionDraft]], *, as_of: date
    ) -> tuple[StudySessionView, ...]:
        """Insert a validated plan's drafts as one batch in the current transaction.

        The caller supplies drafts after checking the preview and current budget.
        """
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.execute("SAVEPOINT study_session_batch")
                try:
                    saved = tuple(
                        self.create(topic_id, draft, as_of=as_of) for topic_id, draft in sessions
                    )
                except BaseException:
                    cursor.execute("ROLLBACK TO study_session_batch")
                    raise
                finally:
                    cursor.execute("RELEASE study_session_batch")
        except sqlite3.Error as error:
            raise PersistenceError("The study sessions could not be saved together.") from error
        return saved

    def get(self, session_id: int) -> StudySessionView | None:
        """Return an active session by ID when its topic and course are active."""
        _validate_id(session_id, "session ID")
        rows = self._read(_ACTIVE_STUDY_SESSIONS + " AND s.session_id = ?", (session_id,))
        return rows[0] if rows else None

    def list(
        self, topic_id: int, *, on_date: date | None = None, status: SessionStatus | None = None
    ) -> list[StudySessionView]:
        """List active sessions for a topic in scheduled date and ID order."""
        _validate_id(topic_id, "topic ID")
        if on_date is not None and type(on_date) is not date:
            raise ValidationError("Choose a local calendar date to filter study sessions.")
        if status is not None and not isinstance(status, SessionStatus):
            raise ValidationError("Choose a valid study-session status.")
        day = on_date.isoformat() if on_date is not None else None
        return self._read(
            _ACTIVE_STUDY_SESSIONS
            + """
            AND s.topic_id = ? AND (? IS NULL OR s.scheduled_date = ?)
            AND (? IS NULL OR s.status = ?)
            ORDER BY s.scheduled_date, s.session_id
            """,
            (topic_id, day, day, status, status),
        )

    def terminal_history(self, topic_id: int) -> list[StudySessionView]:
        """List active completed and missed records without changing overdue sessions."""
        return [
            session
            for session in self.list(topic_id)
            if session.status in (SessionStatus.COMPLETED, SessionStatus.MISSED)
        ]

    def change_status(
        self,
        session_id: int,
        new_status: SessionStatus,
        *,
        as_of: date,
        actual_minutes: int | None = None,
        outcome_at: datetime | None = None,
    ) -> StudySessionView | None:
        """Apply an ordinary transition using the service's local date and UTC outcome time."""
        current = self.get(session_id)
        if current is None:
            return None
        validate_session_transition(current, new_status, as_of=as_of, actual_minutes=actual_minutes)
        updated = replace(
            current, status=new_status, actual_minutes=actual_minutes, outcome_at=outcome_at
        )
        return self._write(
            """
            UPDATE study_sessions SET status = ?, actual_minutes = ?, outcome_at = ?
            WHERE session_id = ? RETURNING *
            """,
            (
                updated.status,
                updated.actual_minutes,
                updated.outcome_at.isoformat() if updated.outcome_at is not None else None,
                session_id,
            ),
        )

    def reschedule(
        self, session_id: int, draft: SessionDraft, *, as_of: date
    ) -> StudySessionView | None:
        """Move a planned session in place or create a replacement for a missed one."""
        current = self.get(session_id)
        if current is None:
            return None
        validate_session_reschedule(current, draft, as_of=as_of)
        if current.status == SessionStatus.MISSED:
            return self._insert(current.topic_id, draft, rescheduled_from_id=session_id)
        return self._write(
            """
            UPDATE study_sessions SET scheduled_date = ?, planned_minutes = ?
            WHERE session_id = ? RETURNING *
            """,
            (draft.scheduled_date.isoformat(), draft.planned_minutes, session_id),
        )

    def _insert(
        self, topic_id: int, draft: SessionDraft, *, rescheduled_from_id: int | None = None
    ) -> StudySessionView:
        """Store a new planned session and return its generated record."""
        session = self._write(
            """
            INSERT INTO study_sessions (
                topic_id, scheduled_date, planned_minutes, rescheduled_from_id
            )
            SELECT t.topic_id, ?, ?, ?
            FROM topics AS t JOIN courses AS c ON c.course_id = t.course_id
            WHERE t.topic_id = ? AND t.deleted_at IS NULL AND c.deleted_at IS NULL
            RETURNING *
            """,
            (
                draft.scheduled_date.isoformat(),
                draft.planned_minutes,
                rescheduled_from_id,
                topic_id,
            ),
        )
        if session is None:
            raise NotFoundError("The topic is unavailable.")
        return session

    def _read(self, statement: str, parameters: tuple[object, ...]) -> list[StudySessionView]:
        """Read one session from the current transaction."""
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                return [_session_from_row(row) for row in cursor.execute(statement, parameters)]
        except sqlite3.Error as error:
            raise PersistenceError("The study sessions could not be read.") from error

    def _write(self, statement: str, parameters: tuple[object, ...]) -> StudySessionView | None:
        """Persist a validated session change within the current transaction."""
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.row_factory = sqlite3.Row
                row = cursor.execute(statement, parameters).fetchone()
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise ConflictError(
                    "A study session already occupies that date or has an active replacement."
                ) from error
            raise PersistenceError("The study session could not be saved.") from error
        except sqlite3.Error as error:
            raise PersistenceError("The study session could not be saved.") from error
        return _session_from_row(row) if row is not None else None


class PreferencesRepository:
    """Store preferences for the account ID already resolved by the application service."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Bind user preference persistence to the authorized transaction."""
        _require_transaction(connection, "study preference")
        self._connection = connection

    def get(self, owner_id: int) -> StudyPreferences | None:
        """Return saved preferences, leaving an account without a row untouched."""
        _validate_id(owner_id, "preference owner ID")
        try:
            return self._row(
                """SELECT owner_id, daily_budget_minutes, theme
                   FROM study_preferences WHERE owner_id = ?""",
                (owner_id,),
            )
        except sqlite3.Error as error:
            raise PersistenceError("The study preferences could not be read.") from error

    def save(self, owner_id: int, data: PreferencesInput) -> StudyPreferences:
        """Insert or update one account's preferences and return the persisted values."""
        _validate_id(owner_id, "preference owner ID")
        try:
            saved = self._row(
                """
                INSERT INTO study_preferences (owner_id, daily_budget_minutes, theme)
                VALUES (?, ?, ?)
                ON CONFLICT (owner_id) DO UPDATE SET
                    daily_budget_minutes = excluded.daily_budget_minutes,
                    theme = excluded.theme
                RETURNING owner_id, daily_budget_minutes, theme
                """,
                (owner_id, data.daily_budget_minutes, data.theme),
            )
        except sqlite3.Error as error:
            raise PersistenceError("The study preferences could not be saved.") from error
        if saved is None:
            raise PersistenceError("The study preferences could not be saved.")
        return saved

    def _row(self, statement: str, parameters: tuple[object, ...]) -> StudyPreferences | None:
        """Convert persisted preferences to the account-scoped preference type."""
        with closing(self._connection.cursor()) as cursor:
            cursor.row_factory = sqlite3.Row
            row = cursor.execute(statement, parameters).fetchone()
        if row is None:
            return None
        try:
            return StudyPreferences(
                owner_id=row["owner_id"],
                daily_budget_minutes=row["daily_budget_minutes"],
                theme=row["theme"],
            )
        except (IndexError, TypeError, ValueError) as error:
            raise PersistenceError("The saved study preferences could not be read.") from error
