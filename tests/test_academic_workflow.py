"""Ordinary academic validation and study-session workflow tests."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from services.academic_contracts import (
    AssessmentResultDraft,
    CourseDraft,
    PreferencesView,
    SessionDraft,
    SessionStatus,
    StudySessionView,
    TopicDraft,
)
from services.academic_workflow import (
    validate_assessment_date,
    validate_session_reschedule,
    validate_session_schedule,
    validate_session_transition,
)
from services.application_errors import ApplicationError, InvalidTransitionError, ValidationError

DAY = date(2026, 12, 3)
YESTERDAY = DAY - timedelta(days=1)
TOMORROW = DAY + timedelta(days=1)
OUTCOME = datetime(2026, 12, 3, 9, tzinfo=UTC)

PLANNED = SessionStatus.PLANNED
IN_PROGRESS = SessionStatus.IN_PROGRESS
COMPLETED = SessionStatus.COMPLETED
MISSED = SessionStatus.MISSED


def _session(status=PLANNED, scheduled_date=DAY):
    return StudySessionView(
        session_id=1,
        topic_id=2,
        scheduled_date=scheduled_date,
        planned_minutes=25,
        status=status,
        actual_minutes=20 if status == COMPLETED else None,
        outcome_at=OUTCOME if status in (COMPLETED, MISSED) else None,
    )


def test_course_and_topic_forms_normalize_text_and_keep_optional_deadlines():
    course = CourseDraft(code="  DEMO-101 ", name=" Sample course ")
    assert (course.code, course.name, course.description) == ("DEMO-101", "Sample course", "")
    assert TopicDraft(title=" Sample topic ").title == "Sample topic"
    assert TopicDraft(title="Sample topic").next_assessment_on is None
    assert TopicDraft(title="Sample topic", next_assessment_on=YESTERDAY).next_assessment_on == (
        YESTERDAY
    )


@pytest.mark.parametrize(
    ("constructor", "fields", "message"),
    [
        (CourseDraft, {"code": " ", "name": "Sample"}, "course code"),
        (CourseDraft, {"code": "X" * 21, "name": "Sample"}, "course code"),
        (CourseDraft, {"code": "X", "name": "N" * 101}, "course name"),
        (CourseDraft, {"code": "X", "name": "N", "description": "D" * 501}, "description"),
        (TopicDraft, {"title": " "}, "topic title"),
        (TopicDraft, {"title": "Sample", "difficulty": True}, "difficulty"),
        (TopicDraft, {"title": "Sample", "difficulty": 6}, "difficulty"),
        (TopicDraft, {"title": "Sample", "next_assessment_on": OUTCOME}, "calendar date"),
        (SessionDraft, {"scheduled_date": OUTCOME, "planned_minutes": 1}, "calendar date"),
        (SessionDraft, {"scheduled_date": DAY, "planned_minutes": 0}, "planned minutes"),
        (SessionDraft, {"scheduled_date": DAY, "planned_minutes": 1441}, "planned minutes"),
        (PreferencesView, {"daily_budget_minutes": -1}, "daily budget"),
        (PreferencesView, {"daily_budget_minutes": 1441}, "daily budget"),
        (PreferencesView, {"theme": "sepia"}, "theme"),
    ],
)
def test_invalid_fields_return_readable_compatible_errors(constructor, fields, message):
    with pytest.raises(ValidationError, match=message) as caught:
        constructor(**fields)
    assert isinstance(caught.value, ValueError)
    assert isinstance(caught.value, ApplicationError)


@pytest.mark.parametrize("score", [0, 65.25, 100])
def test_accepts_valid_score_boundaries(score):
    draft = AssessmentResultDraft(
        assessment_name=" Practice ", attempted_on=DAY, score_percent=score
    )
    assert (draft.assessment_name, draft.score_percent) == ("Practice", score)


@pytest.mark.parametrize("score", [float("nan"), float("inf"), -1, 100.01, 12.345, True])
def test_invalid_assessment_scores(score):
    with pytest.raises(ValidationError, match="Score"):
        AssessmentResultDraft(assessment_name="Practice", attempted_on=DAY, score_percent=score)


def test_attempt_number_is_positive():
    with pytest.raises(ValidationError, match="attempt number"):
        AssessmentResultDraft(
            assessment_name="Practice", attempted_on=DAY, score_percent=0, attempt_no=0
        )


def test_assessment_and_schedule_dates_use_explicit_local_day():
    for day in (YESTERDAY, DAY):
        draft = AssessmentResultDraft(assessment_name="Practice", attempted_on=day, score_percent=0)
        validate_assessment_date(draft, as_of=DAY)
    future = AssessmentResultDraft(
        assessment_name="Practice", attempted_on=TOMORROW, score_percent=0
    )
    with pytest.raises(ValidationError, match="future"):
        validate_assessment_date(future, as_of=DAY)

    for day in (DAY, TOMORROW):
        validate_session_schedule(SessionDraft(scheduled_date=day, planned_minutes=1), as_of=DAY)
    historical = SessionDraft(scheduled_date=YESTERDAY, planned_minutes=1440)
    with pytest.raises(ValidationError, match="today or a future date"):
        validate_session_schedule(historical, as_of=DAY)
    with pytest.raises(ValidationError, match="local calendar date"):
        validate_session_schedule(historical, as_of=OUTCOME)


@pytest.mark.parametrize("source", list(SessionStatus))
@pytest.mark.parametrize("target", list(SessionStatus))
def test_transition_matrix(source, target):
    allowed = {
        (PLANNED, IN_PROGRESS),
        (PLANNED, MISSED),
        (IN_PROGRESS, COMPLETED),
        (IN_PROGRESS, MISSED),
    }
    session = _session(source)
    minutes = 25 if target == COMPLETED else None
    if (source, target) in allowed:
        validate_session_transition(session, target, as_of=DAY, actual_minutes=minutes)
    else:
        with pytest.raises(InvalidTransitionError, match="Cannot change"):
            validate_session_transition(session, target, as_of=DAY, actual_minutes=minutes)
    assert session.status == source


@pytest.mark.parametrize(
    ("source", "target"), [(PLANNED, IN_PROGRESS), (PLANNED, MISSED), (IN_PROGRESS, MISSED)]
)
def test_cannot_start_or_mark_missed_before_schedule(source, target):
    session = _session(source, scheduled_date=TOMORROW)
    with pytest.raises(InvalidTransitionError, match="scheduled date"):
        validate_session_transition(session, target, as_of=DAY)
    validate_session_transition(session, target, as_of=TOMORROW)


@pytest.mark.parametrize("minutes", [None, 0, 1441, 1.5, True])
def test_completion_requires_valid_actual_minutes(minutes):
    with pytest.raises(ValidationError, match="actual study minutes"):
        validate_session_transition(
            _session(IN_PROGRESS), COMPLETED, as_of=DAY, actual_minutes=minutes
        )


def test_completion_accepts_minute_boundaries_and_rejects_raw_status():
    for minutes in (1, 1440):
        validate_session_transition(
            _session(IN_PROGRESS), COMPLETED, as_of=DAY, actual_minutes=minutes
        )
    with pytest.raises(ValidationError, match="status"):
        validate_session_transition(_session(), "in_progress", as_of=DAY)


@pytest.mark.parametrize("status", list(SessionStatus))
def test_reschedule_preserves_existing_session_and_checks_date(status):
    session = _session(status, scheduled_date=YESTERDAY)
    draft = SessionDraft(scheduled_date=TOMORROW, planned_minutes=50)
    if status in (PLANNED, MISSED):
        validate_session_reschedule(session, draft, as_of=DAY)
        with pytest.raises(ValidationError, match="today or a future date"):
            validate_session_reschedule(
                session,
                SessionDraft(
                    scheduled_date=YESTERDAY,
                    planned_minutes=50,
                ),
                as_of=DAY,
            )
    else:
        with pytest.raises(InvalidTransitionError, match="Only planned or missed"):
            validate_session_reschedule(session, draft, as_of=DAY)
    assert (session.scheduled_date, session.status, session.planned_minutes) == (
        YESTERDAY,
        status,
        25,
    )
    if status == MISSED:
        assert session.outcome_at == OUTCOME


@pytest.mark.parametrize(
    ("status", "outcome", "message"),
    [
        (COMPLETED, None, "require an outcome"),
        (PLANNED, OUTCOME, "Only completed or missed"),
        (MISSED, OUTCOME.isoformat(), "timezone-aware UTC"),
        (MISSED, OUTCOME.replace(tzinfo=None), "timezone-aware UTC"),
        (MISSED, OUTCOME.astimezone(timezone(timedelta(hours=8))), "timezone-aware UTC"),
    ],
)
def test_record_outcome_must_match_status_and_be_utc(status, outcome, message):
    with pytest.raises(ValidationError, match=message):
        StudySessionView(
            session_id=1,
            topic_id=2,
            scheduled_date=DAY,
            planned_minutes=25,
            status=status,
            outcome_at=outcome,
            actual_minutes=20,
        )
