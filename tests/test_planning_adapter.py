"""Contract and planning examples using a synthetic service snapshot."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from services import learning_engine
from services.academic_contracts import (
    AssessmentResultView,
    CourseView,
    MasteryState,
    PreferencesView,
    SessionStatus,
    StudyActivity,
    StudySessionView,
    TopicRecord,
)
from services.learning_engine import LearningRisk
from services.planning_adapter import AcademicSnapshot, dashboard_summary, preview_plan, rank_topics

DAY = date(2026, 12, 3)
COURSE = CourseView(course_id=1, code=" M101 ", name=" Sample course ")
TOPIC = TopicRecord(course_id=1, topic_id=2, title=" Sample topic ", difficulty=1)
BASE = AcademicSnapshot(DAY, timezone(timedelta(hours=8)), (COURSE,), (TOPIC,), (), ())


def result(key, score, day=DAY, topic=2):
    return AssessmentResultView(
        result_id=key,
        topic_id=topic,
        assessment_name="Practice",
        attempt_no=key,
        attempted_on=day,
        score_percent=score,
    )


def session(key, status, *, topic=2, outcome=None, planned=10, actual=None, day=DAY):
    return StudySessionView(
        session_id=key,
        topic_id=topic,
        scheduled_date=day,
        status=status,
        outcome_at=outcome,
        planned_minutes=planned,
        actual_minutes=actual,
    )


def preview(snapshot=BASE, budget=60, day=DAY):
    return preview_plan(snapshot, day, budget, preview_ref="example-preview")


def test_optional_deadline_and_zero_score_are_distinct_from_unknown():
    (row,) = rank_topics(BASE)
    assert row.days_until_assessment is None
    assert "No assessment deadline set." in row.explanation
    assert row.mastery_percent is None and row.risk_level == LearningRisk.MODERATE
    assert row.review_urgency == 1
    assert row.priority_percent == 35
    snapshot = replace(BASE, results=(result(1, 0),))
    (known,) = rank_topics(snapshot)
    assert known.mastery_percent == 0 and known.risk_level == LearningRisk.HIGH
    assert known.review_urgency == 0 and known.priority_percent == 40


@pytest.mark.parametrize("offset, expected", [(0, 0), (3, 3 / 7), (7, 1), (9, 1)])
def test_seven_day_review(offset, expected):
    snapshot = replace(BASE, results=(result(1, 100, DAY - timedelta(days=offset)),))
    (row,) = rank_topics(snapshot)
    assert row.review_urgency == expected


@pytest.mark.parametrize(
    ("score", "state"),
    [
        (None, MasteryState.NOT_STARTED),
        (0, MasteryState.WEAK),
        (59.99, MasteryState.WEAK),
        (60, MasteryState.DEVELOPING),
        (79.99, MasteryState.DEVELOPING),
        (80, MasteryState.MASTERED),
        (100, MasteryState.MASTERED),
    ],
)
def test_mastery_thresholds_distinguish_a_real_zero_from_missing(score, state):
    snapshot = BASE if score is None else replace(BASE, results=(result(1, score),))
    (row,) = rank_topics(snapshot)
    assert row.mastery_percent == score
    assert row.mastery_state is state


def test_review_changes_from_initial_learning_to_due_and_resets_with_activity():
    (initial,) = preview().allocations
    assert initial.activity.kind is StudyActivity.CONCEPT_REVIEW

    instant = datetime(2026, 12, 3, 9, tzinfo=UTC)
    learned = replace(
        BASE,
        sessions=(session(1, SessionStatus.COMPLETED, actual=12, outcome=instant),),
    )
    (row,) = rank_topics(learned)
    assert row.mastery_state is MasteryState.LEARNING and row.mastery_percent is None
    assert row.activity.kind is StudyActivity.RETRIEVAL_PRACTICE

    assessed = replace(learned, results=(result(1, 80),))
    day_six, day_seven = (DAY + timedelta(days=n) for n in (6, 7))
    (early,) = preview(assessed, day=day_six).allocations
    (due,) = preview(assessed, day=day_seven).allocations
    assert early.activity.kind is StudyActivity.CONCEPT_REVIEW
    assert due.activity.kind is StudyActivity.DISTRIBUTED_REVIEW
    assert "7 days" in due.activity.reason

    updated = replace(
        assessed,
        as_of_date=day_six,
        sessions=(
            session(
                2,
                SessionStatus.COMPLETED,
                day=day_six,
                actual=12,
                outcome=instant + timedelta(days=6),
            ),
        ),
    )
    (reset,) = preview(updated, day=day_seven).allocations
    assert reset.activity.kind is StudyActivity.CONCEPT_REVIEW


def test_plan_date_controls_both_urgencies_but_future_evidence_is_excluded():
    topic = replace(TOPIC, next_assessment_on=date(2026, 12, 7))
    snapshot = replace(
        BASE,
        topics=(topic,),
        results=(result(1, 100), result(2, 0, date(2026, 12, 5))),
        sessions=(session(1, SessionStatus.PLANNED, day=date(2026, 12, 5)),),
    )
    (today,) = rank_topics(snapshot)
    assert today.days_until_assessment == 4
    (allocation,) = preview(snapshot, day=date(2026, 12, 6)).allocations
    assert "Days to assessment: 1." in allocation.explanation
    assert allocation.priority_percent == pytest.approx(30 * 13 / 14 + 15 * 3 / 7)
    (overdue,) = preview(snapshot, day=date(2026, 12, 8)).allocations
    assert "Days to assessment: -1." in overdue.explanation


def test_utc_outcomes_use_local_dates_and_tied_outcomes_use_id():
    instant = datetime(2026, 12, 2, 17, tzinfo=UTC)  # Dec 3 in the application calendar.
    snapshot = replace(
        BASE,
        sessions=(
            session(2, SessionStatus.MISSED, outcome=instant),
            session(1, SessionStatus.COMPLETED, outcome=instant, actual=12),
            session(3, SessionStatus.COMPLETED, outcome=instant + timedelta(days=1), actual=15),
        ),
    )
    (row,) = rank_topics(snapshot)
    assert row.review_urgency == 0 and row.last_session_missed
    assert row.priority_percent == pytest.approx(20 + 15 * 0.25)
    assert dashboard_summary(snapshot).completed_study_minutes == 12


def test_preview_reserves_minutes_across_all_topics_and_preserves_order():
    topics = tuple(replace(TOPIC, topic_id=i) for i in (1, 2, 3, 10))
    instant = datetime(2026, 12, 3, tzinfo=UTC)
    snapshot = replace(
        BASE,
        topics=topics,
        sessions=(
            session(1, SessionStatus.PLANNED, topic=1),
            session(2, SessionStatus.IN_PROGRESS, topic=3),
            session(3, SessionStatus.COMPLETED, topic=1, actual=5, outcome=instant),
            session(4, SessionStatus.MISSED, topic=3, outcome=instant),
        ),
    )
    plan = preview(snapshot, 26)
    assert (plan.reserved_minutes, plan.available_minutes, plan.allocated_minutes) == (25, 1, 1)
    assert [(a.topic_id, a.allocated_minutes) for a in plan.allocations] == [(10, 1)]
    assert plan.unallocated_minutes == 0 and plan.preview_ref == "example-preview"
    assert preview(snapshot, 20).allocations == ()
    assert [r.topic_id for r in rank_topics(replace(BASE, topics=topics))] == [1, 10, 2, 3]


def test_unallocated_budget_and_dashboard_empty_data():
    empty = replace(BASE, topics=())
    assert preview(empty).unallocated_minutes == 60
    assert dashboard_summary(empty).average_mastery_percent is None
    assert preview(BASE, 0).allocations == ()


def test_dashboard_averages_topics_and_counts_overdue_subset():
    snapshot = replace(
        BASE,
        topics=(TOPIC, replace(TOPIC, topic_id=10), replace(TOPIC, topic_id=3)),
        results=(result(1, 100), *(result(i, 60, topic=10) for i in (2, 3, 4))),
        sessions=(session(1, SessionStatus.PLANNED, day=DAY - timedelta(days=1)),),
    )
    summary = dashboard_summary(snapshot)
    assert summary.average_mastery_percent == 80
    assert (summary.assessed_topic_count, summary.unassessed_topic_count) == (2, 1)
    assert (summary.on_track_topic_count, summary.high_risk_topic_count) == (1, 0)
    assert summary.overdue_session_count == summary.planned_session_count == 1


@pytest.mark.parametrize("budget", [-1, 1441, True])
def test_invalid_budget(budget):
    with pytest.raises(ValueError):
        preview(budget=budget)


def test_contract_validation_and_snapshot_scope():
    assert (COURSE.code, COURSE.name, TOPIC.title) == ("M101", "Sample course", "Sample topic")
    assert PreferencesView().daily_budget_minutes == 120
    with pytest.raises(ValueError):
        result(1, 99.999)
    with pytest.raises(ValueError):
        session(1, SessionStatus.COMPLETED, actual=10)
    with pytest.raises(ValueError):
        replace(BASE, topics=(TOPIC, TOPIC))
    with pytest.raises(ValueError):
        replace(BASE, courses=())
    with pytest.raises(ValueError):
        preview(day=DAY - timedelta(days=1))
    with pytest.raises(LookupError):
        rank_topics(BASE, 999)


def test_score_history_reaches_engine_in_attempt_date_then_result_id_order(monkeypatch):
    snapshot = replace(
        BASE,
        results=(result(3, 70), result(9, 40, DAY - timedelta(days=1)), result(2, 55)),
    )
    captured = []
    engine_rank_topics = learning_engine.rank_topics

    def capture_inputs(topics):
        inputs = tuple(topics)
        captured.extend(inputs)
        return engine_rank_topics(inputs)

    monkeypatch.setattr(learning_engine, "rank_topics", capture_inputs)
    rank_topics(snapshot)

    (topic,) = captured
    assert topic.scores == (40, 55, 70)


def test_snapshot_recalculates_mastery_after_retake_correction_and_removal():
    first = result(1, 40, DAY - timedelta(days=1))
    retake = result(2, 80)
    initial = replace(BASE, results=(first,))
    retaken = replace(initial, results=(first, retake))
    corrected = replace(retaken, results=(replace(first, score_percent=60), retake))
    removed = replace(corrected, results=(retake,))

    assert rank_topics(initial)[0].mastery_percent == 40
    assert rank_topics(retaken)[0].mastery_percent == 60
    assert rank_topics(corrected)[0].mastery_percent == 70
    assert rank_topics(removed)[0].mastery_percent == 80


@pytest.mark.parametrize(("offset", "expected_priority"), [(None, 0), (0, 30), (-1, 30)])
def test_deadline_priority_distinguishes_missing_from_due_or_overdue(offset, expected_priority):
    deadline = None if offset is None else DAY + timedelta(days=offset)
    snapshot = replace(
        BASE, topics=(replace(TOPIC, next_assessment_on=deadline),), results=(result(1, 100),)
    )

    (row,) = rank_topics(snapshot)
    assert row.days_until_assessment == offset
    assert row.priority_percent == expected_priority


def test_newer_completion_clears_missed_signal_and_open_sessions_leave_it_clear():
    morning = datetime(2026, 12, 3, 1, tzinfo=UTC)
    missed = session(1, SessionStatus.MISSED, outcome=morning)
    completed = session(2, SessionStatus.COMPLETED, outcome=morning + timedelta(hours=1), actual=10)
    after_miss = replace(BASE, sessions=(missed,))
    after_completion = replace(after_miss, sessions=(completed, missed))
    with_open_sessions = replace(
        after_completion,
        sessions=(
            *after_completion.sessions,
            session(3, SessionStatus.PLANNED, day=DAY + timedelta(days=1)),
            session(4, SessionStatus.IN_PROGRESS),
        ),
    )

    assert rank_topics(after_miss)[0].last_session_missed
    (row,) = rank_topics(after_completion)
    assert not row.last_session_missed
    assert row.review_urgency == 0
    assert rank_topics(with_open_sessions) == [row]
