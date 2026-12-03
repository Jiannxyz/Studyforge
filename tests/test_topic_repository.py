"""SQLite Topic tests using fictional data and the shipped schema."""

import sqlite3
from datetime import UTC, date, timedelta

import pytest

from data.db import initialize_database
from data.repositories import CourseRepository, TopicRepository
from data.sqlite_connection import sqlite_transaction
from services.academic_contracts import CourseDraft, TopicDraft
from services.application_errors import (
    ConflictError,
    NotFoundError,
    PersistenceError,
    ValidationError,
)
from services.planning_adapter import AcademicSnapshot, rank_topics


@pytest.fixture
def course_database(tmp_path):
    path = initialize_database(tmp_path / "topics.db")
    with sqlite_transaction(path) as connection:
        owner_id = connection.execute(
            """
            INSERT INTO users (username, password_hash, display_name, is_active)
            VALUES (?, ?, ?, ?)
            """,
            ("sample-user", "fixture-marker", "Sample Student", 1),
        ).lastrowid
        courses = CourseRepository(connection)
        course = courses.create(owner_id, CourseDraft(code="SAMPLE-101", name="Sample Course"))
        other_course = courses.create(
            owner_id, CourseDraft(code="SAMPLE-102", name="Other Sample Course")
        )
    return path, course, other_course


def test_reopen_preserves_topic_id_and_engine_inputs(course_database):
    path, course, _ = course_database
    as_of = date(2026, 12, 4)
    deadline = as_of + timedelta(days=3)
    with sqlite_transaction(path) as connection:
        topic = TopicRepository(connection).create(
            course.course_id,
            TopicDraft(title=" Retrieval practice ", difficulty=5, next_assessment_on=deadline),
        )

    initialize_database(path)
    with sqlite_transaction(path) as connection:
        reopened = TopicRepository(connection).get(topic.topic_id)
        assert reopened == topic
        assert reopened.title == "Retrieval practice"
        assert CourseRepository(connection).get(course.course_id) == course
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    snapshot = AcademicSnapshot(as_of, UTC, (course,), (reopened,), (), ())
    (ranked_topic,) = rank_topics(snapshot)
    assert ranked_topic.topic_id == topic.topic_id
    assert ranked_topic.difficulty == 5
    assert ranked_topic.days_until_assessment == 3
    assert ranked_topic.mastery_percent is None


def test_search_orders_topics_and_accepts_only_matching_course(course_database):
    path, course, other_course = course_database
    with sqlite_transaction(path) as connection:
        repository = TopicRepository(connection)
        first = repository.create(course.course_id, TopicDraft(title="z Retrieval"))
        second = repository.create(course.course_id, TopicDraft(title="A retrieval"))
        third = repository.create(other_course.course_id, TopicDraft(title="retrieval"))
        assert repository.list(course.course_id, " RETRIEVAL ") == [second, first]
        assert repository.list(other_course.course_id, "retrieval") == [third]
        assert repository.list(course.course_id, "%") == []
        assert repository.list(course.course_id, "missing") == []
        assert all(row.next_assessment_on is None for row in (first, second, third))


def test_create_and_update_reject_duplicate_active_titles(course_database):
    path, course, other_course = course_database
    with sqlite_transaction(path) as connection:
        repository = TopicRepository(connection)
        first = repository.create(course.course_id, TopicDraft(title="Graph traversal"))
        second = repository.create(course.course_id, TopicDraft(title="Trees"))
        with pytest.raises(ConflictError, match="title already exists"):
            repository.create(course.course_id, TopicDraft(title="graph traversal"))
        with pytest.raises(ConflictError, match="title already exists"):
            repository.update(second.topic_id, TopicDraft(title="graph traversal"))
        assert repository.get(second.topic_id) == second
        assert repository.create(other_course.course_id, TopicDraft(title=first.title)).title == (
            first.title
        )


def test_update_preserves_parent_and_can_clear_deadline(course_database):
    path, course, _ = course_database
    with sqlite_transaction(path) as connection:
        repository = TopicRepository(connection)
        topic = repository.create(
            course.course_id,
            TopicDraft(title="Planning", next_assessment_on=date(2026, 12, 8)),
        )
        saved = repository.update(
            topic.topic_id, TopicDraft(title="Revised planning", difficulty=1)
        )
        assert (saved.topic_id, saved.course_id) == (topic.topic_id, course.course_id)
        assert (saved.title, saved.difficulty, saved.next_assessment_on) == (
            "Revised planning",
            1,
            None,
        )
        assert repository.get(topic.topic_id) == saved
        assert repository.get(topic.topic_id + 1) is None
        assert repository.update(topic.topic_id + 1, TopicDraft(title="Missing")) is None


def test_relationships_and_soft_deletion(course_database):
    path, course, other_course = course_database
    with sqlite_transaction(path) as connection:
        repository = TopicRepository(connection)
        topic = repository.create(course.course_id, TopicDraft(title="Practice"))
        archived = "2026-12-04T00:00:00Z"
        connection.execute(
            "UPDATE topics SET deleted_at = ? WHERE topic_id = ?", (archived, topic.topic_id)
        )
        assert repository.get(topic.topic_id) is None
        assert repository.update(topic.topic_id, TopicDraft(title="Archived")) is None
        assert repository.list(course.course_id) == []
        assert (
            repository.create(course.course_id, TopicDraft(title="practice")).topic_id
            != topic.topic_id
        )
        connection.execute(
            "UPDATE courses SET deleted_at = ? WHERE course_id = ?",
            (archived, other_course.course_id),
        )
        for unavailable_id in (other_course.course_id, 999):
            with pytest.raises(NotFoundError, match="course is unavailable"):
                repository.create(unavailable_id, TopicDraft(title="Invalid"))
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute(
                "INSERT INTO topics(course_id, title) VALUES (?, ?)", (999, "Missing")
            )


@pytest.mark.parametrize("difficulty", [0, 6, 2.5, True])
def test_invalid_topic_difficulty_is_rejected(difficulty):
    with pytest.raises(ValidationError, match="difficulty"):
        TopicDraft(title="Invalid", difficulty=difficulty)


@pytest.mark.parametrize("difficulty", [0, 6, 2.5])
def test_sqlite_rejects_invalid_difficulty(course_database, difficulty):
    path, course, _ = course_database
    with sqlite_transaction(path) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(
                "INSERT INTO topics(course_id, title, difficulty) VALUES (?, ?, ?)",
                (course.course_id, "Invalid", difficulty),
            )
        assert TopicRepository(connection).list(course.course_id) == []


def test_malformed_stored_deadline_returns_a_friendly_error(course_database):
    path, course, _ = course_database
    with sqlite_transaction(path) as connection:
        repository = TopicRepository(connection)
        topic = repository.create(course.course_id, TopicDraft(title="Practice"))
        connection.execute(
            "UPDATE topics SET next_assessment_on = ? WHERE topic_id = ?",
            ("", topic.topic_id),
        )
        with pytest.raises(PersistenceError, match="saved topic could not be read"):
            repository.get(topic.topic_id)
