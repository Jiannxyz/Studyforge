"""Headless planner command tests using the application service interface."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from unittest.mock import Mock

import pytest

from services.academic_contracts import (
    PlanAllocation,
    PlanPreview,
    PlanSaveResult,
    PreferencesView,
    RankedTopic,
    Saved,
    SessionDraft,
    SessionStatus,
    StudySessionView,
)
from services.application_errors import (
    ConflictError,
    InvalidTransitionError,
    NotFoundError,
    PersistenceError,
    StalePlanError,
    ValidationError,
)
from services.learning_engine import LearningRisk
from services.planner_port import PlannerService
from viewmodels.app_state import AcademicChange, AcademicState
from viewmodels.planner import PlannerViewModel

DAY = date(2026, 12, 3)
PLAN_DAY = DAY + timedelta(days=1)
ALLOCATION = PlanAllocation(2, "Graph traversal", 90, 35, "No assessment deadline set.")
PREVIEW = PlanPreview(
    preview_ref="demo-preview",
    as_of_date=DAY,
    plan_date=PLAN_DAY,
    budget_minutes=120,
    reserved_minutes=30,
    available_minutes=90,
    allocated_minutes=90,
    unallocated_minutes=0,
    allocations=(ALLOCATION,),
)
EXISTING = StudySessionView(session_id=10, topic_id=1, scheduled_date=PLAN_DAY, planned_minutes=30)
NEW_SESSION = StudySessionView(
    session_id=11, topic_id=2, scheduled_date=PLAN_DAY, planned_minutes=90
)
RECEIPT = PlanSaveResult(sessions=(NEW_SESSION,), allocated_minutes=90)
RECOMMENDATION = RankedTopic(
    topic_id=2,
    course_id=1,
    course_name="Discrete Mathematics",
    topic_title="Graph traversal",
    difficulty=1,
    mastery_percent=None,
    risk_level=LearningRisk.MODERATE,
    priority_percent=35,
    rank=1,
    days_until_assessment=None,
    review_urgency=1,
    last_session_missed=False,
    explanation="No assessment deadline set.",
)


@pytest.fixture
def service() -> Mock:
    mock = Mock(spec=PlannerService)
    mock.preview_plan.return_value = PREVIEW
    return mock


def test_ranking_and_session_loads_forward_filters_and_keep_last_confirmed_rows(service):
    planner = PlannerViewModel(service)

    def rank_topics(course_id):
        assert planner.is_loading_rankings and course_id == 1
        return [RECOMMENDATION]

    def list_sessions(on_date, topic_id, status):
        assert planner.is_loading_sessions
        assert (on_date, topic_id, status) == (PLAN_DAY, 1, SessionStatus.PLANNED)
        return [EXISTING]

    service.rank_topics.side_effect = rank_topics
    service.list_sessions.side_effect = list_sessions

    assert planner.load_rankings(1)
    assert planner.load_sessions(PLAN_DAY, 1, SessionStatus.PLANNED)
    assert planner.ranked_topics == (RECOMMENDATION,)
    assert planner.sessions == (EXISTING,)
    assert planner.sessions_on_date == PLAN_DAY

    service.rank_topics.side_effect = PersistenceError("Could not load rankings.")
    service.list_sessions.side_effect = PersistenceError("Could not load sessions.")
    assert not planner.load_rankings()
    assert not planner.load_sessions(DAY)
    assert planner.ranked_topics == (RECOMMENDATION,)
    assert planner.sessions == (EXISTING,) and planner.sessions_on_date == PLAN_DAY
    assert planner.ranking_error == "Could not load rankings."
    assert planner.session_error == "Could not load sessions."
    assert not planner.is_loading_rankings and not planner.is_loading_sessions

    service.rank_topics.side_effect = None
    service.rank_topics.return_value = []
    service.list_sessions.side_effect = None
    service.list_sessions.return_value = []
    assert planner.load_rankings()
    assert planner.load_sessions(DAY)
    assert planner.ranked_topics == planner.sessions == ()
    assert planner.ranking_error is None and planner.session_error is None


def test_preview_uses_default_and_preserves_service_totals_without_saving(service):
    planner = PlannerViewModel(service)

    def preview_plan(plan_date, budget_minutes):
        assert planner.is_previewing
        assert (plan_date, budget_minutes) == (PLAN_DAY, 120)
        return PREVIEW

    service.preview_plan.side_effect = preview_plan
    assert planner.preview_plan(PLAN_DAY) is PREVIEW
    assert planner.preview is PREVIEW
    assert planner.preview.reserved_minutes == 30
    assert planner.can_save and not planner.is_previewing
    service.save_plan.assert_not_called()


def test_budget_override_is_temporary_and_explicit_edits_invalidate_preview(service):
    planner = PlannerViewModel(service, preferences=PreferencesView(daily_budget_minutes=60))
    bigger = replace(
        PREVIEW,
        budget_minutes=1440,
        available_minutes=1410,
        allocated_minutes=1410,
        allocations=(replace(ALLOCATION, allocated_minutes=1410),),
    )
    smaller = replace(
        PREVIEW,
        budget_minutes=60,
        available_minutes=30,
        allocated_minutes=30,
        allocations=(replace(ALLOCATION, allocated_minutes=30),),
    )
    service.preview_plan.side_effect = (bigger, smaller)

    assert planner.preview_plan(PLAN_DAY, 1440) is bigger
    service.preview_plan.assert_called_with(PLAN_DAY, 1440)
    planner.invalidate_preview()
    assert planner.preview is None and not planner.can_save
    assert planner.preview_plan(PLAN_DAY) is smaller
    service.preview_plan.assert_called_with(PLAN_DAY, 60)


@pytest.mark.parametrize(("budget", "available"), [(0, 0), (120, 90)])
def test_empty_preview_is_valid_but_cannot_be_saved(service, budget, available):
    planner = PlannerViewModel(service)
    assert planner.save_plan() is None
    empty = replace(
        PREVIEW,
        budget_minutes=budget,
        available_minutes=available,
        allocated_minutes=0,
        unallocated_minutes=available,
        allocations=(),
    )
    service.preview_plan.return_value = empty

    assert planner.preview_plan(PLAN_DAY, budget) is empty
    service.preview_plan.assert_called_once_with(PLAN_DAY, budget)
    assert planner.preview_error is None and not planner.can_save
    assert planner.save_plan() is None
    assert planner.save_error == "Generate a preview with study time before saving."
    service.save_plan.assert_not_called()


@pytest.mark.parametrize("budget", [-1, 1441, True, 30.5])
def test_invalid_budget_clears_previous_preview_without_calling_service(service, budget):
    planner = PlannerViewModel(service)
    assert planner.preview_plan(PLAN_DAY) is PREVIEW

    assert planner.preview_plan(PLAN_DAY, budget) is None
    assert planner.preview is None and not planner.can_save
    assert planner.preview_error == "Enter a whole-minute budget from 0 to 1440."
    service.preview_plan.assert_called_once_with(PLAN_DAY, 120)


def test_invalid_date_and_service_preview_error_leave_no_saveable_preview(service):
    planner = PlannerViewModel(service)
    assert planner.preview_plan(datetime(2026, 12, 3)) is None
    assert planner.preview_error == "Choose a local calendar date for the study plan."
    service.preview_plan.assert_not_called()

    assert planner.preview_plan(PLAN_DAY) is PREVIEW
    service.preview_plan.side_effect = ValidationError("Choose today or a future date.")
    assert planner.preview_plan(DAY - timedelta(days=1)) is None
    assert planner.preview is None and not planner.can_save and not planner.is_previewing
    assert planner.preview_error == "Choose today or a future date."


def test_stale_response_invalidates_preview_and_requires_regeneration(service):
    planner = PlannerViewModel(service)
    planner.preview_plan(PLAN_DAY)
    service.save_plan.side_effect = StalePlanError("Plan has changed.")

    assert planner.save_plan() is None
    assert planner.preview is None and not planner.can_save
    assert planner.save_error == "The plan preview is out of date. Generate a new preview."
    assert not planner.is_saving
    assert planner.save_plan() is None
    service.save_plan.assert_called_once_with(PREVIEW)
    service.list_sessions.assert_not_called()

    assert planner.preview_plan(PLAN_DAY) is PREVIEW
    assert planner.can_save and planner.save_error is None


def test_retryable_save_error_keeps_same_preview_and_success_refreshes_plan_date(service):
    planner = PlannerViewModel(service)
    planner.preview_plan(PLAN_DAY)
    service.save_plan.side_effect = PersistenceError("Could not save the plan.")

    assert planner.save_plan() is None
    assert planner.preview is PREVIEW and planner.can_save
    assert planner.save_error == "Could not save the plan."
    service.list_sessions.assert_not_called()

    def save_plan(preview):
        assert preview is PREVIEW and planner.is_saving and not planner.can_save
        return RECEIPT

    service.save_plan.side_effect = save_plan
    service.list_sessions.return_value = [EXISTING, NEW_SESSION]
    assert planner.save_plan() is RECEIPT
    assert planner.last_plan_save is RECEIPT
    assert planner.preview is None and not planner.can_save and not planner.is_saving
    assert planner.save_error is None
    assert planner.sessions == (EXISTING, NEW_SESSION)
    service.list_sessions.assert_called_once_with(on_date=PLAN_DAY, topic_id=None, status=None)


def test_successful_save_returns_receipt_when_refresh_fails(service):
    planner = PlannerViewModel(service)
    service.save_plan.return_value = RECEIPT
    service.list_sessions.side_effect = (
        [EXISTING],
        PersistenceError("Could not refresh sessions."),
        [EXISTING, NEW_SESSION],
    )
    assert planner.load_sessions(PLAN_DAY)
    planner.preview_plan(PLAN_DAY)

    assert planner.save_plan() is RECEIPT
    assert planner.preview is None and not planner.can_save
    assert planner.save_error is None
    assert planner.session_error == "Could not refresh sessions."
    assert planner.sessions == (EXISTING,)
    assert planner.load_sessions(PLAN_DAY)
    assert planner.sessions == (EXISTING, NEW_SESSION)
    assert planner.session_error is None
    service.save_plan.assert_called_once_with(PREVIEW)


def test_session_details_empty_history_and_refresh_preserve_filters(service):
    planner = PlannerViewModel(service)
    assert not planner.sessions_are_empty
    service.list_sessions.return_value = []
    assert planner.load_sessions(PLAN_DAY, 1, SessionStatus.COMPLETED)
    assert planner.sessions_are_empty

    def get_session(session_id):
        assert session_id == EXISTING.session_id and planner.is_loading_session_detail
        return EXISTING

    service.get_session.side_effect = get_session
    assert planner.load_session(EXISTING.session_id) == EXISTING
    service.get_session.side_effect = NotFoundError("The study session is unavailable.")
    assert planner.load_session(99) is None
    assert planner.selected_session == EXISTING
    assert planner.session_detail_error == "The study session is unavailable."
    assert not planner.is_loading_session_detail

    service.list_sessions.side_effect = PersistenceError("Could not refresh sessions.")
    assert not planner.load_sessions(DAY, 2, SessionStatus.MISSED)
    assert planner.sessions_are_empty
    service.list_sessions.side_effect = None
    assert planner.refresh_sessions()
    service.list_sessions.assert_called_with(
        on_date=PLAN_DAY, topic_id=1, status=SessionStatus.COMPLETED
    )


def test_manual_schedule_and_reschedule_publish_once_per_confirmed_save(service):
    state = AcademicState()
    events = Mock()
    state.subscribe(events)
    planner = PlannerViewModel(service, academic_state=state)
    another_planner = PlannerViewModel(service, academic_state=state)
    assert planner.preview_plan(PLAN_DAY) is PREVIEW
    assert another_planner.preview_plan(PLAN_DAY) is PREVIEW

    def create(topic_id, draft):
        assert planner.is_saving_session
        assert (topic_id, draft) == (1, SessionDraft(scheduled_date=PLAN_DAY, planned_minutes=30))
        return Saved(EXISTING)

    service.list_sessions.return_value = [EXISTING]
    service.create_session.side_effect = create
    assert planner.create_session(1, PLAN_DAY, 30) == Saved(EXISTING)
    assert planner.preview is another_planner.preview is None
    assert planner.sessions == (EXISTING,)
    events.assert_called_once_with(AcademicChange.STUDY_SESSIONS_CHANGED)

    service.get_session.return_value = EXISTING
    assert planner.load_session(EXISTING.session_id) == EXISTING
    moved = replace(EXISTING, scheduled_date=PLAN_DAY + timedelta(days=1), planned_minutes=45)
    receipt = Saved(moved, undo_id=20)
    service.reschedule_session.return_value = receipt
    service.list_sessions.return_value = [moved]
    assert planner.reschedule_session(EXISTING.session_id, moved.scheduled_date, 45) is receipt
    service.reschedule_session.assert_called_once_with(
        EXISTING.session_id, SessionDraft(scheduled_date=moved.scheduled_date, planned_minutes=45)
    )
    assert planner.selected_session == moved and planner.sessions == (moved,)
    assert planner.last_session_save is receipt and not planner.is_saving_session
    assert events.call_count == 2


def test_session_status_commands_use_workflow_and_keep_receipt_after_refresh_error(service):
    state = AcademicState()
    events = Mock()
    state.subscribe(events)
    planner = PlannerViewModel(service, academic_state=state)
    service.list_sessions.return_value = [EXISTING]
    assert planner.load_sessions(PLAN_DAY, 1, SessionStatus.PLANNED)
    service.rank_topics.return_value = [RECOMMENDATION]
    assert planner.load_rankings(course_id=7)
    assert planner.preview_plan(PLAN_DAY) is PREVIEW
    assert planner.available_transitions(EXISTING, as_of=DAY) == ()
    assert planner.available_transitions(EXISTING, as_of=PLAN_DAY) == (
        SessionStatus.IN_PROGRESS,
        SessionStatus.MISSED,
    )

    started = replace(EXISTING, status=SessionStatus.IN_PROGRESS)
    undoable_start = Saved(started, undo_id=21)
    service.change_session_status.return_value = undoable_start
    service.list_sessions.side_effect = PersistenceError("Could not refresh sessions.")
    assert (
        planner.change_session_status(EXISTING.session_id, SessionStatus.IN_PROGRESS)
        is undoable_start
    )
    service.change_session_status.assert_called_once_with(
        EXISTING.session_id, SessionStatus.IN_PROGRESS, None
    )
    service.list_sessions.assert_called_with(
        on_date=PLAN_DAY, topic_id=1, status=SessionStatus.PLANNED
    )
    assert planner.last_session_save is undoable_start and planner.session_save_error is None
    assert planner.session_error == "Could not refresh sessions." and planner.sessions == (
        EXISTING,
    )
    assert planner.preview is None and not planner.can_save
    assert planner.available_transitions(started, as_of=PLAN_DAY) == (
        SessionStatus.COMPLETED,
        SessionStatus.MISSED,
    )
    events.assert_called_once_with(AcademicChange.STUDY_SESSIONS_CHANGED)
    service.rank_topics.assert_called_once_with(7)

    outcome = datetime.fromisoformat(f"{PLAN_DAY.isoformat()}T12:00:00+00:00")
    actions = (
        (
            SessionStatus.COMPLETED,
            24,
            replace(started, status=SessionStatus.COMPLETED, actual_minutes=24, outcome_at=outcome),
        ),
        (
            SessionStatus.MISSED,
            None,
            replace(started, status=SessionStatus.MISSED, outcome_at=outcome),
        ),
    )
    for status, minutes, record in actions:
        receipt = Saved(record, undo_id=22)
        service.change_session_status.return_value = receipt
        updated = replace(RECOMMENDATION, last_session_missed=status == SessionStatus.MISSED)
        service.rank_topics.return_value = [updated]
        assert planner.change_session_status(EXISTING.session_id, status, minutes) is receipt
        service.change_session_status.assert_called_with(EXISTING.session_id, status, minutes)
        assert planner.available_transitions(record, as_of=PLAN_DAY) == ()
        assert planner.ranked_topics == (updated,)
        service.rank_topics.assert_called_with(7)
    assert events.call_count == 3
    assert service.rank_topics.call_count == 3


def test_failed_session_mutations_keep_preview_and_do_not_notify_or_refresh(service):
    state = AcademicState()
    events = Mock()
    state.subscribe(events)
    planner = PlannerViewModel(service, academic_state=state)
    assert planner.preview_plan(PLAN_DAY) is PREVIEW

    assert planner.create_session(1, PLAN_DAY, 0) is None
    assert "planned minutes" in planner.session_save_error
    service.create_session.assert_not_called()
    assert planner.change_session_status(EXISTING.session_id, SessionStatus.COMPLETED) is None
    assert "actual study minutes" in planner.session_save_error
    service.change_session_status.assert_not_called()

    service.change_session_status.side_effect = InvalidTransitionError("Session cannot start yet.")
    assert planner.change_session_status(EXISTING.session_id, SessionStatus.IN_PROGRESS) is None
    assert planner.session_save_error == "Session cannot start yet."
    service.reschedule_session.side_effect = ConflictError("A session already occupies that date.")
    assert planner.reschedule_session(EXISTING.session_id, PLAN_DAY, 60) is None
    assert planner.session_save_error == "A session already occupies that date."
    assert planner.preview is PREVIEW and planner.can_save
    assert planner.last_session_save is None and not planner.is_saving_session
    service.list_sessions.assert_not_called()
    events.assert_not_called()
