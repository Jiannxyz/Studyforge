"""Exercise assessment persistence and planning against a temporary SQLite file."""

import os
import sqlite3
import subprocess
import sys
from datetime import UTC, date, timedelta
from pathlib import Path

import pytest

from data.db import initialize_database
from data.repositories import AssessmentResultRepository, CourseRepository, TopicRepository
from data.sqlite_connection import sqlite_transaction
from services import learning_engine
from services.academic_contracts import AssessmentResultDraft, CourseDraft, TopicDraft
from services.application_errors import ConflictError, NotFoundError, ValidationError
from services.learning_engine import LearningRisk
from services.planning_adapter import AcademicSnapshot, dashboard_summary, rank_topics

DAY = date(2026, 12, 4)


def draft(score=75, *, name="Practice Quiz", attempt=1, day=DAY):
    return AssessmentResultDraft(
        assessment_name=name, attempted_on=day, score_percent=score, attempt_no=attempt
    )


@pytest.fixture
def academic_database(tmp_path):
    path = initialize_database(tmp_path / "assessments.db")
    with sqlite_transaction(path) as connection:
        owner_id = connection.execute(
            """INSERT INTO users (username, password_hash, display_name, is_active)
               VALUES (?, ?, ?, ?)""",
            ("sample-user", "fixture-marker", "Sample Student", 1),
        ).lastrowid
        course = CourseRepository(connection).create(
            owner_id, CourseDraft(code="SAMPLE-101", name="Sample Course")
        )
        topics = TopicRepository(connection)
        topic = topics.create(course.course_id, TopicDraft(title="Retrieval practice"))
        other = topics.create(course.course_id, TopicDraft(title="Spaced practice"))
    return path, course, topic, other


def test_fresh_process_reopens_results_and_parents(academic_database):
    path, course, topic, _ = academic_database
    with sqlite_transaction(path) as connection:
        result = AssessmentResultRepository(connection).create(
            topic.topic_id, draft(72.35, name=" Practice Quiz "), as_of=DAY
        )
        assert result.result_id > 0
        assert result.assessment_name == "Practice Quiz"

    script = """
import sys
from pathlib import Path
from data.db import initialize_database
from data.repositories import AssessmentResultRepository, CourseRepository, TopicRepository
from data.sqlite_connection import sqlite_transaction

path = initialize_database(Path(sys.argv[1]))
with sqlite_transaction(path) as connection:
    result = AssessmentResultRepository(connection).get(int(sys.argv[2]))
    topic = TopicRepository(connection).get(result.topic_id)
    course = CourseRepository(connection).get(topic.course_id)
    assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
    print(result.result_id, topic.topic_id, course.course_id, result.score_percent)
"""
    source = Path(__file__).resolve().parents[1] / "src"
    child = subprocess.run(
        [sys.executable, "-B", "-c", script, str(path), str(result.result_id)],
        env={**os.environ, "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    assert child.stdout.strip() == f"{result.result_id} {topic.topic_id} {course.course_id} 72.35"


def test_lists_and_searches_active_attempts_in_date_then_id_order(academic_database):
    path, _, topic, other = academic_database
    with sqlite_transaction(path) as connection:
        results = AssessmentResultRepository(connection)
        first = results.create(topic.topic_id, draft(0, name="Quiz 100%"), as_of=DAY)
        second = results.create(topic.topic_id, draft(100, name="Quiz 100%", attempt=2), as_of=DAY)
        earlier = results.create(
            topic.topic_id, draft(42, name="Practice", day=DAY - timedelta(days=1)), as_of=DAY
        )
        other_result = results.create(other.topic_id, draft(name="Quiz 100%"), as_of=DAY)
        assert first.result_id != second.result_id
        assert results.get(first.result_id) == first
        assert results.list(topic.topic_id) == [earlier, first, second]
        assert results.list(topic.topic_id, " QUIZ ") == [first, second]
        assert results.list(topic.topic_id, "%") == [first, second]
        assert results.list(other.topic_id, "quiz") == [other_result]
        assert results.score_history(topic.topic_id) == (42.0, 0.0, 100.0)


def test_correction_keeps_identity_and_duplicate_attempts_are_rejected(academic_database):
    path, _, topic, _ = academic_database
    with sqlite_transaction(path) as connection:
        results = AssessmentResultRepository(connection)
        first = results.create(topic.topic_id, draft(70, name=" Übungen "), as_of=DAY)
        second = results.create(topic.topic_id, draft(95, name="Übungen", attempt=2), as_of=DAY)
        with pytest.raises(ConflictError, match="attempt number already exists"):
            results.create(topic.topic_id, draft(name=" üBUNGEN "), as_of=DAY)
        with pytest.raises(ConflictError, match="attempt number already exists"):
            results.update(second.result_id, draft(name="übungen"), as_of=DAY)
        assert results.get(second.result_id) == second

        correction = results.update(first.result_id, draft(82.25, name="Übungen"), as_of=DAY)
        assert (correction.result_id, correction.topic_id) == (first.result_id, topic.topic_id)
        assert results.list(topic.topic_id, "ÜBUNGEN") == [correction, second]
        assert results.score_history(topic.topic_id) == (82.25, 95.0)


def test_missing_deleted_and_inactive_parents(academic_database):
    path, _, topic, _ = academic_database
    with sqlite_transaction(path) as connection:
        results = AssessmentResultRepository(connection)
        missing = 1000
        assert results.get(missing) is None
        assert results.update(missing, draft(), as_of=DAY) is None
        assert results.list(missing) == []
        with pytest.raises(NotFoundError, match="topic is unavailable"):
            results.create(missing, draft(), as_of=DAY)
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute(
                """INSERT INTO assessment_results (
                       topic_id, assessment_name, assessment_name_key, attempted_on, score_percent
                   ) VALUES (?, ?, ?, ?, ?)""",
                (missing, "Quiz", "quiz", DAY.isoformat(), 75),
            )

        first = results.create(topic.topic_id, draft(60), as_of=DAY)
        archived = "2026-12-04T00:00:00Z"
        connection.execute(
            "UPDATE assessment_results SET deleted_at = ? WHERE result_id = ?",
            (archived, first.result_id),
        )
        assert results.get(first.result_id) is None
        assert results.update(first.result_id, draft(), as_of=DAY) is None
        assert results.score_history(topic.topic_id) == ()
        replacement = results.create(topic.topic_id, draft(100), as_of=DAY)
        assert replacement.result_id != first.result_id
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(
                "UPDATE assessment_results SET deleted_at = NULL WHERE result_id = ?",
                (first.result_id,),
            )

        connection.execute(
            "UPDATE topics SET deleted_at = ? WHERE topic_id = ?", (archived, topic.topic_id)
        )
        assert results.list(topic.topic_id) == []
        assert results.get(replacement.result_id) is None
        assert results.update(replacement.result_id, draft(), as_of=DAY) is None
        with pytest.raises(NotFoundError, match="topic is unavailable"):
            results.create(topic.topic_id, draft(), as_of=DAY)


@pytest.mark.parametrize("score", [-0.01, 100.01, float("inf"), float("nan"), True, 12.345])
def test_rejects_invalid_scores(score):
    with pytest.raises(ValidationError, match="percent|decimal places"):
        draft(score)


@pytest.mark.parametrize("attempt", [0, -1, 1.5, True])
def test_rejects_invalid_attempt_numbers(attempt):
    with pytest.raises(ValidationError, match="attempt number"):
        draft(attempt=attempt)


def test_invalid_or_future_dates_do_not_change_history(academic_database):
    path, _, topic, _ = academic_database
    with pytest.raises(ValidationError, match="calendar date"):
        draft(day="2026-12-04")
    future = draft(day=DAY + timedelta(days=1))
    with sqlite_transaction(path) as connection:
        results = AssessmentResultRepository(connection)
        with pytest.raises(ValidationError, match="future"):
            results.create(topic.topic_id, future, as_of=DAY)
        with pytest.raises(ValidationError, match="attempt number"):
            results.create(topic.topic_id, draft(attempt=2**63), as_of=DAY)
        assert results.score_history(topic.topic_id) == ()
        result = results.create(topic.topic_id, draft(), as_of=DAY)
        with pytest.raises(ValidationError, match="future"):
            results.update(result.result_id, future, as_of=DAY)
        assert results.get(result.result_id) == result


def test_persisted_history_drives_adaptive_recommendations(academic_database, monkeypatch):
    path, course, topic, other = academic_database
    with sqlite_transaction(path) as connection:
        results = AssessmentResultRepository(connection)

        def snapshot():
            return AcademicSnapshot(
                DAY,
                UTC,
                (course,),
                (topic, other),
                (*reversed(results.list(topic.topic_id)), *results.list(other.topic_id)),
                (),
            )

        assert results.score_history(topic.topic_id) == ()
        first = results.create(topic.topic_id, draft(0), as_of=DAY)
        ranked = {row.topic_id: row for row in rank_topics(snapshot())}
        assert ranked[other.topic_id].mastery_percent is None
        assert ranked[topic.topic_id].mastery_percent == 0
        assert ranked[topic.topic_id].risk_level is LearningRisk.HIGH
        assert "from 1 score(s)" in ranked[topic.topic_id].explanation
        assert results.score_history(topic.topic_id) == (0.0,)

        results.create(
            topic.topic_id, draft(100, attempt=2, day=DAY - timedelta(days=1)), as_of=DAY
        )
        assert results.score_history(topic.topic_id) == (100.0, 0.0)
        results.update(first.result_id, draft(90), as_of=DAY)
        assert results.score_history(topic.topic_id) == (100.0, 90.0)

        original_rank = learning_engine.rank_topics

        def check_scores(inputs):
            ordered = list(inputs)
            assert {item.topic_id: item.scores for item in ordered} == {
                str(topic.topic_id): (100.0, 90.0),
                str(other.topic_id): (),
            }
            return original_rank(ordered)

        monkeypatch.setattr(learning_engine, "rank_topics", check_scores)
        unassessed, improved = rank_topics(snapshot())
        assert unassessed.topic_id == other.topic_id
        assert improved.topic_id == topic.topic_id and improved.rank == 2
        assert improved.mastery_percent == 95 and improved.risk_level is LearningRisk.ON_TRACK
        assert "95% from 2 score(s)" in improved.explanation
        assert improved.priority_percent < ranked[topic.topic_id].priority_percent
        assert dashboard_summary(snapshot()).average_mastery_percent == 95
