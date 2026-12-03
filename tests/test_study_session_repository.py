"""Verify ordinary session storage, workflow, and planning with temporary SQLite files."""

import os
import sqlite3
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from data.db import initialize_database
from data.repositories import (
    AssessmentResultRepository,
    CourseRepository,
    StudySessionRepository,
    TopicRepository,
)
from data.sqlite_connection import sqlite_transaction
from services.academic_contracts import (
    AssessmentResultDraft,
    CourseDraft,
    SessionDraft,
    SessionStatus,
    TopicDraft,
)
from services.application_errors import (
    ConflictError,
    InvalidTransitionError,
    NotFoundError,
    ValidationError,
)
from services.planning_adapter import AcademicSnapshot, dashboard_summary, preview_plan, rank_topics

DAY = date(2026, 12, 4)
NEXT = DAY + timedelta(days=1)
UTC_OUTCOME = datetime(2026, 12, 4, 12, tzinfo=UTC)


def draft(day=DAY, minutes=40):
    return SessionDraft(scheduled_date=day, planned_minutes=minutes)


@pytest.fixture
def database(tmp_path):
    path = initialize_database(tmp_path / "sessions.db")
    with sqlite_transaction(path) as connection:
        owner_id = connection.execute(
            """INSERT INTO users (username, password_hash, display_name, is_active)
               VALUES (?, ?, ?, ?)""",
            ("sample-user", "fixture-marker", "Sample Student", 1),
        ).lastrowid
        course = CourseRepository(connection).create(
            owner_id, CourseDraft(code="SAMPLE-101", name="Sample Course")
        )
        repo = TopicRepository(connection)
        topics = tuple(
            repo.create(course.course_id, TopicDraft(title=title))
            for title in ("Retrieval practice", "Spaced practice", "Interleaving", "Practice tests")
        )
    return path, course, topics


def test_fresh_process_reopens_session_and_preserves_academic_records(database):
    path, course, (topic, *_) = database
    with sqlite_transaction(path) as connection:
        assessment = AssessmentResultRepository(connection).create(
            topic.topic_id,
            AssessmentResultDraft(assessment_name="Practice", attempted_on=DAY, score_percent=80),
            as_of=DAY,
        )
        sessions = StudySessionRepository(connection)
        planned = sessions.create(topic.topic_id, draft(), as_of=DAY)
        sessions.change_status(planned.session_id, SessionStatus.IN_PROGRESS, as_of=DAY)
        completed = sessions.change_status(
            planned.session_id,
            SessionStatus.COMPLETED,
            as_of=DAY,
            actual_minutes=37,
            outcome_at=UTC_OUTCOME,
        )
    script = """
import sys
from pathlib import Path
from data.db import initialize_database
from data.repositories import (
    AssessmentResultRepository, CourseRepository, StudySessionRepository, TopicRepository
)
from data.sqlite_connection import sqlite_transaction

path = initialize_database(Path(sys.argv[1]))
with sqlite_transaction(path) as connection:
    session = StudySessionRepository(connection).get(int(sys.argv[2]))
    topic = TopicRepository(connection).get(session.topic_id)
    course = CourseRepository(connection).get(topic.course_id)
    assessment = AssessmentResultRepository(connection).get(int(sys.argv[3]))
    assert assessment.topic_id == topic.topic_id
    assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
    print(session.session_id, topic.topic_id, course.course_id, assessment.result_id,
          session.status, session.actual_minutes, session.outcome_at.isoformat())
"""
    src = Path(__file__).resolve().parents[1] / "src"
    child = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            script,
            str(path),
            str(completed.session_id),
            str(assessment.result_id),
        ],
        env={**os.environ, "PYTHONPATH": str(src)},
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert child.stdout.strip() == (
        f"{completed.session_id} {topic.topic_id} {course.course_id} {assessment.result_id} "
        f"completed 37 {UTC_OUTCOME.isoformat()}"
    )


def test_session_reads_filter_by_date_and_status_without_mutating_overdue_rows(database):
    path, _, (topic, other, *_) = database
    yesterday = DAY - timedelta(days=1)
    with sqlite_transaction(path) as connection:
        sessions = StudySessionRepository(connection)
        next_session = sessions.create(topic.topic_id, draft(NEXT), as_of=DAY)
        missed = sessions.create(topic.topic_id, draft(), as_of=DAY)
        missed = sessions.change_status(
            missed.session_id, SessionStatus.MISSED, as_of=DAY, outcome_at=UTC_OUTCOME
        )
        today = sessions.create(topic.topic_id, draft(), as_of=DAY)
        overdue = sessions.create(topic.topic_id, draft(yesterday), as_of=yesterday)
        sessions.create(other.topic_id, draft(), as_of=DAY)

        assert sessions.list(topic.topic_id) == [overdue, missed, today, next_session]
        assert sessions.list(topic.topic_id, on_date=DAY) == [missed, today]
        assert sessions.list(topic.topic_id, on_date=DAY, status=SessionStatus.PLANNED) == [today]
        assert sessions.terminal_history(topic.topic_id) == [missed]
        assert sessions.get(overdue.session_id).status == SessionStatus.PLANNED
        assert overdue.is_overdue(DAY) and not today.is_overdue(DAY)
        assert not missed.is_overdue(NEXT)


def test_missing_and_deleted_sessions_and_topic_relationship(database):
    path, _, (topic, *_) = database
    with sqlite_transaction(path) as connection:
        sessions = StudySessionRepository(connection)
        unknown = 1000
        assert sessions.get(unknown) is None
        assert sessions.list(unknown) == []
        assert sessions.reschedule(unknown, draft(), as_of=DAY) is None
        assert sessions.change_status(unknown, SessionStatus.IN_PROGRESS, as_of=DAY) is None
        with pytest.raises(NotFoundError, match="topic is unavailable"):
            sessions.create(unknown, draft(), as_of=DAY)
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute(
                """INSERT INTO study_sessions (topic_id, scheduled_date, planned_minutes)
                   VALUES (?, ?, ?)""",
                (unknown, DAY.isoformat(), 30),
            )
        archived = sessions.create(topic.topic_id, draft(), as_of=DAY)
        connection.execute(
            "UPDATE study_sessions SET deleted_at = ? WHERE session_id = ?",
            (UTC_OUTCOME.isoformat(), archived.session_id),
        )
        assert sessions.get(archived.session_id) is None
        assert sessions.list(topic.topic_id) == []
        replacement = sessions.create(topic.topic_id, draft(), as_of=DAY)
        assert replacement.session_id != archived.session_id
        connection.execute(
            "UPDATE topics SET deleted_at = ? WHERE topic_id = ?",
            (UTC_OUTCOME.isoformat(), topic.topic_id),
        )
        assert sessions.get(replacement.session_id) is None
        with pytest.raises(NotFoundError, match="topic is unavailable"):
            sessions.create(topic.topic_id, draft(NEXT), as_of=DAY)


@pytest.mark.parametrize("minutes", [0, 1441, True, 1.5])
def test_invalid_planned_minutes(minutes):
    with pytest.raises(ValidationError, match="planned minutes"):
        draft(minutes=minutes)


def test_dates_and_status_transitions_keep_terminal_history(database):
    path, _, (topic, *_) = database
    with sqlite_transaction(path) as connection:
        sessions = StudySessionRepository(connection)
        with pytest.raises(ValidationError, match="today or a future date"):
            sessions.create(topic.topic_id, draft(DAY - timedelta(days=1)), as_of=DAY)
        with pytest.raises(ValidationError, match="local calendar date"):
            draft(UTC_OUTCOME)
        future = sessions.create(topic.topic_id, draft(NEXT, 1), as_of=DAY)
        for status in (SessionStatus.IN_PROGRESS, SessionStatus.MISSED):
            with pytest.raises(InvalidTransitionError, match="on or after"):
                sessions.change_status(future.session_id, status, as_of=DAY)

        planned = sessions.create(topic.topic_id, draft(minutes=1440), as_of=DAY)
        with pytest.raises(InvalidTransitionError, match="planned to completed"):
            sessions.change_status(planned.session_id, SessionStatus.COMPLETED, as_of=DAY)
        started = sessions.change_status(planned.session_id, SessionStatus.IN_PROGRESS, as_of=DAY)
        assert started.status == SessionStatus.IN_PROGRESS and started.outcome_at is None
        for minutes in (None, 0, 1441, True, 1.5):
            with pytest.raises(ValidationError, match="[Aa]ctual study minutes"):
                sessions.change_status(
                    started.session_id,
                    SessionStatus.COMPLETED,
                    as_of=DAY,
                    actual_minutes=minutes,
                    outcome_at=UTC_OUTCOME,
                )
        with pytest.raises(ValidationError, match="timezone-aware UTC"):
            sessions.change_status(
                started.session_id,
                SessionStatus.MISSED,
                as_of=DAY,
                outcome_at=UTC_OUTCOME.astimezone(timezone(timedelta(hours=8))),
            )
        with pytest.raises(ValidationError, match="outcome timestamp"):
            sessions.change_status(started.session_id, SessionStatus.MISSED, as_of=DAY)
        assert sessions.get(started.session_id) == started
        missed = sessions.change_status(
            started.session_id, SessionStatus.MISSED, as_of=DAY, outcome_at=UTC_OUTCOME
        )
        assert missed.outcome_at == UTC_OUTCOME and missed.actual_minutes is None
        with pytest.raises(InvalidTransitionError, match="missed to in progress"):
            sessions.change_status(missed.session_id, SessionStatus.IN_PROGRESS, as_of=DAY)
        assert sessions.terminal_history(topic.topic_id) == [missed]


def test_rescheduling_preserves_ids_and_missed_history_and_prevents_duplicates(database):
    path, _, (topic, *_) = database
    later = NEXT + timedelta(days=1)
    with sqlite_transaction(path) as connection:
        sessions = StudySessionRepository(connection)
        original = sessions.create(topic.topic_id, draft(), as_of=DAY)
        moved = sessions.reschedule(original.session_id, draft(NEXT, 75), as_of=DAY)
        assert (moved.session_id, moved.topic_id) == (original.session_id, topic.topic_id)
        assert (moved.scheduled_date, moved.planned_minutes) == (NEXT, 75)
        assert sessions.list(topic.topic_id) == [moved]
        with pytest.raises(ConflictError):
            sessions.create(topic.topic_id, draft(NEXT), as_of=DAY)

        today = sessions.create(topic.topic_id, draft(), as_of=DAY)
        with pytest.raises(ConflictError):
            sessions.reschedule(today.session_id, draft(NEXT), as_of=DAY)
        missed = sessions.change_status(
            today.session_id, SessionStatus.MISSED, as_of=DAY, outcome_at=UTC_OUTCOME
        )
        replacement = sessions.reschedule(missed.session_id, draft(later), as_of=DAY)
        assert replacement.session_id != missed.session_id
        assert (
            replacement.topic_id == missed.topic_id and replacement.status == SessionStatus.PLANNED
        )
        assert replacement.rescheduled_from_id == missed.session_id
        with pytest.raises(ConflictError):
            sessions.reschedule(missed.session_id, draft(later + timedelta(days=1)), as_of=DAY)
        assert sessions.get(missed.session_id) == missed

        running = sessions.change_status(moved.session_id, SessionStatus.IN_PROGRESS, as_of=NEXT)
        with pytest.raises(ConflictError):
            sessions.create(topic.topic_id, draft(NEXT), as_of=NEXT)
        with pytest.raises(InvalidTransitionError, match="Only planned or missed"):
            sessions.reschedule(running.session_id, draft(later), as_of=NEXT)
        finished = sessions.change_status(
            running.session_id,
            SessionStatus.COMPLETED,
            as_of=NEXT,
            actual_minutes=70,
            outcome_at=UTC_OUTCOME + timedelta(days=1),
        )
        with pytest.raises(InvalidTransitionError, match="Only planned or missed"):
            sessions.reschedule(finished.session_id, draft(later), as_of=NEXT)
        assert sessions.terminal_history(topic.topic_id) == [missed, finished]


def test_batch_rolls_back_partial_inserts_and_leaves_caller_transaction_usable(database):
    path, _, (topic, other, *_) = database
    with sqlite_transaction(path) as connection:
        sessions = StudySessionRepository(connection)
        existing = sessions.create(topic.topic_id, draft(), as_of=DAY)
        with pytest.raises(ConflictError):
            sessions.create_many(((other.topic_id, draft()), (topic.topic_id, draft())), as_of=DAY)
        assert sessions.list(other.topic_id) == []
        assert sessions.list(topic.topic_id) == [existing]
        assert sessions.create(other.topic_id, draft(), as_of=DAY).topic_id == other.topic_id


def test_persisted_sessions_supply_planning_reservations_and_learning_history(database):
    path, course, topics = database
    planned_topic, running_topic, completed_topic, missed_topic = topics
    with sqlite_transaction(path) as connection:
        sessions = StudySessionRepository(connection)
        sessions.create(planned_topic.topic_id, draft(minutes=20), as_of=DAY)
        running = sessions.create(running_topic.topic_id, draft(minutes=30), as_of=DAY)
        sessions.change_status(running.session_id, SessionStatus.IN_PROGRESS, as_of=DAY)
        completed = sessions.create(completed_topic.topic_id, draft(minutes=45), as_of=DAY)
        sessions.change_status(completed.session_id, SessionStatus.IN_PROGRESS, as_of=DAY)
        sessions.change_status(
            completed.session_id,
            SessionStatus.COMPLETED,
            as_of=DAY,
            actual_minutes=40,
            outcome_at=UTC_OUTCOME,
        )
        missed = sessions.create(missed_topic.topic_id, draft(minutes=55), as_of=DAY)
        sessions.change_status(
            missed.session_id, SessionStatus.MISSED, as_of=DAY, outcome_at=UTC_OUTCOME
        )

        def snapshot():
            history = tuple(row for topic in topics for row in sessions.list(topic.topic_id))
            return AcademicSnapshot(DAY, UTC, (course,), topics, (), history)

        current = snapshot()
        by_id = {row.topic_id: row for row in rank_topics(current)}
        assert by_id[completed_topic.topic_id].review_urgency == 0
        assert not by_id[completed_topic.topic_id].last_session_missed
        assert by_id[missed_topic.topic_id].last_session_missed
        assert by_id[missed_topic.topic_id].review_urgency == 1
        assert by_id[planned_topic.topic_id].review_urgency == 1
        assert all(row.mastery_percent is None for row in by_id.values())

        dashboard = dashboard_summary(current)
        assert dashboard.completed_study_minutes == 40
        assert dashboard.planned_session_count == dashboard.in_progress_session_count == 1
        assert dashboard.completed_session_count == dashboard.missed_session_count == 1
        assert dashboard.assessed_topic_count == 0
        assert preview_plan(current, DAY, 50, preview_ref="no-budget").available_minutes == 0
        preview = preview_plan(current, DAY, 120, preview_ref="sample-plan")
        assert (preview.reserved_minutes, preview.available_minutes, preview.allocated_minutes) == (
            90,
            30,
            30,
        )
        assert {row.topic_id for row in preview.allocations} == {
            completed_topic.topic_id,
            missed_topic.topic_id,
        }
        saved = sessions.create_many(
            (
                (row.topic_id, draft(preview.plan_date, row.allocated_minutes))
                for row in preview.allocations
            ),
            as_of=DAY,
        )
        assert sum(session.planned_minutes for session in saved) == 30
        after_save = preview_plan(snapshot(), DAY, 120, preview_ref="after-batch")
        assert after_save.reserved_minutes == 120 and after_save.available_minutes == 0
