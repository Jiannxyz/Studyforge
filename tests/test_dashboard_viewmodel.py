"""Verify dashboard projections and shared state using fictional academic snapshots."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from threading import Event
from unittest.mock import Mock

import pytest

from services.academic_contracts import (
    AssessmentResultView,
    CourseDraft,
    CourseView,
    PreferencesView,
    Saved,
    SessionStatus,
    StudySessionView,
    TopicRecord,
    UndoEntity,
    UndoReceipt,
)
from services.application_errors import ConflictError, PersistenceError
from services.assessment_port import AssessmentService
from services.course_port import CourseService
from services.dashboard_port import DashboardService
from services.learning_engine import LearningRisk
from services.planner_port import PlannerService
from services.planning_adapter import (
    AcademicSnapshot,
    dashboard_summary,
    dashboard_view,
    preview_plan,
    rank_topics,
)
from services.preferences_port import PreferencesService
from services.undo_port import UndoService
from viewmodels.app_state import AcademicChange, AcademicState
from viewmodels.assessments import AssessmentsViewModel
from viewmodels.courses import CoursesViewModel
from viewmodels.dashboard import DashboardRiskRow, DashboardViewModel
from viewmodels.planner import PlannerViewModel
from viewmodels.settings import SettingsViewModel
from viewmodels.undo import UndoViewModel

DAY = date(2026, 12, 4)
NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)
COURSE = CourseView(course_id=1, code="SAMPLE", name="Sample course")
TOPIC = TopicRecord(topic_id=1, course_id=1, title="Retrieval")
BASE = AcademicSnapshot(DAY, UTC, (COURSE,), (TOPIC,), (), ())
EMPTY = replace(BASE, courses=(), topics=())
STARTED = StudySessionView(
    session_id=1,
    topic_id=1,
    scheduled_date=DAY,
    planned_minutes=30,
    status=SessionStatus.IN_PROGRESS,
)


def score(result_id, topic_id, percent):
    return AssessmentResultView(
        result_id=result_id,
        topic_id=topic_id,
        assessment_name="Sample quiz",
        attempted_on=DAY,
        score_percent=percent,
    )


def minutes(session_id, status, *, day=DAY, planned=30, actual=None):
    return StudySessionView(
        session_id=session_id,
        topic_id=1,
        scheduled_date=day,
        planned_minutes=planned,
        status=status,
        actual_minutes=actual,
        outcome_at=NOW if status in (SessionStatus.COMPLETED, SessionStatus.MISSED) else None,
    )


def mock_dashboard(snapshot=BASE, preferences=PreferencesView()):
    service = Mock(spec=DashboardService)
    service.get_dashboard.return_value = dashboard_view(snapshot, preferences)
    return service


@pytest.mark.parametrize(("snapshot", "course_count"), [(EMPTY, 0), (replace(BASE, topics=()), 1)])
def test_dashboard_empty_states_and_course_with_no_topics(snapshot, course_count):
    service = mock_dashboard(snapshot)
    dashboard = DashboardViewModel(service)
    assert dashboard.dashboard is None and dashboard.error is None and not dashboard.is_empty

    def read():
        assert dashboard.is_loading
        return dashboard_view(snapshot, PreferencesView())

    service.get_dashboard.side_effect = read
    assert dashboard.refresh()
    assert dashboard.is_empty is (course_count == 0)
    assert dashboard.summary.course_count == course_count
    assert dashboard.summary.topic_count == 0
    assert dashboard.summary.average_mastery_percent is None
    assert dashboard.ranked_topics == dashboard.upcoming_assessments == ()
    assert dashboard.dashboard.as_of_date == DAY
    assert dashboard.dashboard.reserved_minutes == 0
    assert dashboard.dashboard.available_minutes == 120
    assert len(dashboard.risk_summary) == 4
    assert all(row.count == 0 and row.share_percent is None for row in dashboard.risk_summary)
    assert not dashboard.is_loading


def test_risk_distribution_counts_unassessed_topics_and_refreshes():
    state = AcademicState()
    topics = (TOPIC, *(replace(TOPIC, topic_id=key) for key in (2, 3, 4)))
    snapshot = replace(BASE, topics=topics, results=(score(1, 1, 95), score(2, 2, 70)))
    service = mock_dashboard(snapshot)
    dashboard = DashboardViewModel(service, academic_state=state)
    assert dashboard.refresh()
    assert dashboard.risk_summary == (
        DashboardRiskRow("On Track", 1, 25),
        DashboardRiskRow("Moderate Risk", 1, 25),
        DashboardRiskRow("High Risk", 0, 0),
        DashboardRiskRow("Unassessed", 2, 50),
    )

    service.get_dashboard.return_value = dashboard_view(
        replace(snapshot, results=(*snapshot.results, score(3, 3, 0))), PreferencesView()
    )
    state.notify(AcademicChange.ASSESSMENTS_CHANGED)
    assert dashboard.risk_summary[-2:] == (
        DashboardRiskRow("High Risk", 1, 25),
        DashboardRiskRow("Unassessed", 1, 25),
    )


def test_dashboard_uses_existing_ranking_summary_and_reservation_rules():
    topics = (
        replace(TOPIC, next_assessment_on=DAY + timedelta(days=3)),
        replace(TOPIC, topic_id=2, next_assessment_on=DAY),
        replace(TOPIC, topic_id=3, next_assessment_on=DAY - timedelta(days=1)),
        replace(TOPIC, topic_id=4),
        replace(TOPIC, topic_id=5, next_assessment_on=DAY, difficulty=5),
    )
    evidence = replace(
        BASE,
        topics=topics,
        results=(score(1, 1, 100), score(2, 2, 0), score(3, 2, 0)),
        sessions=(
            minutes(1, SessionStatus.PLANNED, planned=20),
            minutes(2, SessionStatus.IN_PROGRESS, planned=15),
            minutes(3, SessionStatus.COMPLETED, planned=40, actual=30),
            minutes(4, SessionStatus.MISSED, planned=25),
            minutes(5, SessionStatus.PLANNED, day=DAY - timedelta(days=1)),
        ),
    )
    preferences = PreferencesView(60, "dark")
    dashboard = DashboardViewModel(mock_dashboard(evidence, preferences))
    assert dashboard.refresh()
    summary = dashboard.summary
    assert summary == dashboard_summary(evidence)
    assert (summary.course_count, summary.topic_count) == (1, 5)
    assert (summary.assessed_topic_count, summary.unassessed_topic_count) == (2, 3)
    assert (summary.on_track_topic_count, summary.high_risk_topic_count) == (1, 1)
    assert summary.average_mastery_percent == 50
    assert (summary.planned_session_count, summary.in_progress_session_count) == (2, 1)
    assert (summary.completed_session_count, summary.missed_session_count) == (1, 1)
    assert (summary.overdue_session_count, summary.completed_study_minutes) == (1, 30)
    assert dashboard.ranked_topics == tuple(rank_topics(evidence))
    rows = {topic.topic_id: topic for topic in dashboard.ranked_topics}
    assert rows[2].mastery_percent == 0 and rows[2].risk_level == LearningRisk.HIGH
    assert rows[4].mastery_percent is None and "Not yet assessed" in rows[4].explanation
    today = [row for row in dashboard.ranked_topics if row.days_until_assessment == 0]
    assert dashboard.upcoming_assessments == (*today, rows[1])
    view = dashboard.dashboard
    plan = preview_plan(evidence, DAY, 60, preview_ref="sample-preview")
    assert view.daily_budget_minutes == 60
    assert view.reserved_minutes == plan.reserved_minutes == 65
    assert view.available_minutes == plan.available_minutes == 0
    assert dashboard_view(evidence, PreferencesView(0)).available_minutes == 0


def test_failed_refresh_keeps_last_confirmed_dashboard():
    service = mock_dashboard()
    dashboard = DashboardViewModel(service)
    assert dashboard.refresh()
    confirmed = dashboard.dashboard
    service.get_dashboard.side_effect = PersistenceError("Could not refresh dashboard.")

    assert not dashboard.refresh()
    assert dashboard.dashboard is confirmed and dashboard.error == "Could not refresh dashboard."
    assert not dashboard.is_loading
    service.get_dashboard.side_effect = None
    assert dashboard.refresh()
    assert dashboard.error is None


def test_confirmed_changes_during_read_discard_old_result_and_share_one_followup():
    state = AcademicState()
    service = mock_dashboard()
    dashboard = DashboardViewModel(service, academic_state=state)
    assert dashboard.refresh()
    original = dashboard.dashboard
    stale = dashboard_view(replace(BASE, results=(score(1, 1, 10),)), PreferencesView())
    newest = dashboard_view(replace(BASE, results=(score(1, 1, 90),)), PreferencesView())
    entered = Event()
    release = Event()

    def delayed_read():
        entered.set()
        assert release.wait(timeout=5)
        return stale

    def newest_read():
        assert dashboard.dashboard is original
        return newest

    service.get_dashboard.side_effect = delayed_read
    with ThreadPoolExecutor(max_workers=1) as pool:
        read = pool.submit(dashboard.refresh)
        try:
            assert entered.wait(timeout=5)
            assert dashboard.is_loading and not dashboard.refresh()
            state.notify(AcademicChange.ASSESSMENTS_CHANGED)
            state.notify(AcademicChange.PLAN_SAVED)
            assert service.get_dashboard.call_count == 2
            service.get_dashboard.side_effect = newest_read
        finally:
            release.set()
        assert read.result(timeout=5)

    assert dashboard.dashboard is newest
    assert dashboard.summary.average_mastery_percent == 90
    assert service.get_dashboard.call_count == 3


def test_close_clears_previous_dashboard_and_discards_an_in_flight_read():
    state = AcademicState()
    service = mock_dashboard()
    dashboard = DashboardViewModel(service, academic_state=state)
    assert dashboard.refresh()
    entered = Event()
    release = Event()

    def delayed_read():
        entered.set()
        assert release.wait(timeout=5)
        return dashboard_view(BASE, PreferencesView())

    service.get_dashboard.side_effect = delayed_read
    with ThreadPoolExecutor(max_workers=1) as pool:
        read = pool.submit(dashboard.refresh)
        try:
            assert entered.wait(timeout=5)
            dashboard.close()
            dashboard.close()
            state.notify(AcademicChange.COURSES_CHANGED)
            state.update_preferences(PreferencesView(75))
            assert dashboard.dashboard is None and not dashboard.is_loading
        finally:
            release.set()
        assert not read.result(timeout=5)

    assert not dashboard.refresh()
    assert dashboard.summary is None and dashboard.ranked_topics == ()
    assert service.get_dashboard.call_count == 2


def test_course_saves_refresh_dashboard_and_keep_receipt_if_refresh_fails():
    state = AcademicState()
    read = mock_dashboard(EMPTY)
    dashboard = DashboardViewModel(read, academic_state=state)
    course_service = Mock(spec=CourseService)
    courses = CoursesViewModel(course_service, academic_state=state)
    course_service.list_courses.return_value = [COURSE]
    course_service.create_course.return_value = Saved(COURSE)
    assert dashboard.refresh() and dashboard.is_empty
    read.get_dashboard.return_value = dashboard_view(BASE, PreferencesView())
    assert courses.create_course("SAMPLE", "Sample course") == Saved(COURSE)
    assert dashboard.summary.course_count == 1

    edited = replace(COURSE, name="Revised course")
    edit_receipt = Saved(edited)
    course_service.update_course.return_value = edit_receipt
    read.get_dashboard.side_effect = PersistenceError("Dashboard refresh failed.")
    assert courses.update_course(1, "SAMPLE", "Revised course") is edit_receipt
    course_service.update_course.assert_called_once_with(
        1, CourseDraft(code="SAMPLE", name="Revised course")
    )
    assert courses.save_error is None and dashboard.error == "Dashboard refresh failed."
    assert dashboard.summary.course_count == 1


def test_confirmed_budget_changes_refresh_dashboard_without_theme_only_reads():
    state = AcademicState()
    read = mock_dashboard(replace(BASE, sessions=(STARTED,)))
    dashboard = DashboardViewModel(read, academic_state=state)
    preferences = Mock(spec=PreferencesService)
    settings = SettingsViewModel(preferences, academic_state=state)
    preferences.get_preferences.return_value = PreferencesView()
    assert dashboard.refresh()
    settings.load_preferences()
    settings.theme = "dark"
    preferences.save_preferences.return_value = PreferencesView(120, "dark")
    assert settings.save_preferences() == PreferencesView(120, "dark")
    read.get_dashboard.assert_called_once_with()

    settings.daily_budget_minutes = 45
    preferences.save_preferences.return_value = PreferencesView(45, "dark")
    read.get_dashboard.return_value = dashboard_view(
        replace(BASE, sessions=(STARTED,)), PreferencesView(45, "dark")
    )
    assert settings.save_preferences() == PreferencesView(45, "dark")
    assert read.get_dashboard.call_count == 2
    assert dashboard.dashboard.daily_budget_minutes == 45
    assert dashboard.dashboard.reserved_minutes == 30
    assert dashboard.dashboard.available_minutes == 15


def test_assessment_session_and_undo_refresh_dashboard_with_shared_viewmodels():
    state = AcademicState()
    snapshot = replace(BASE, sessions=(STARTED,))
    dashboard_service = Mock(spec=DashboardService)
    dashboard_service.get_dashboard.side_effect = lambda: dashboard_view(
        snapshot, PreferencesView()
    )
    assessment_service = Mock(spec=AssessmentService)
    planner_service = Mock(spec=PlannerService)
    undo_service = Mock(spec=UndoService)
    undo_service.list_available_undo.return_value = []
    dashboard = DashboardViewModel(dashboard_service, academic_state=state)
    assessments = AssessmentsViewModel(assessment_service, academic_state=state)
    planner = PlannerViewModel(planner_service, academic_state=state)
    undo = UndoViewModel(undo_service, academic_state=state)

    def record(topic_id, draft):
        nonlocal snapshot
        result = score(1, topic_id, draft.score_percent)
        snapshot = replace(snapshot, results=(result,))
        return Saved(result)

    def complete(session_id, status, actual_minutes):
        nonlocal snapshot
        assert session_id == STARTED.session_id
        completed = replace(STARTED, status=status, actual_minutes=actual_minutes, outcome_at=NOW)
        snapshot = replace(snapshot, sessions=(completed,))
        return Saved(completed, undo_id=12)

    def restore(undo_id):
        nonlocal snapshot
        snapshot = replace(snapshot, sessions=(STARTED,))
        return UndoReceipt(undo_id, {UndoEntity.STUDY_SESSION: (STARTED.session_id,)})

    assessment_service.record_assessment_result.side_effect = record
    assessment_service.list_assessment_results.side_effect = lambda *_: list(snapshot.results)
    planner_service.list_sessions.side_effect = lambda **_: list(snapshot.sessions)
    planner_service.rank_topics.side_effect = lambda course_id: rank_topics(snapshot, course_id)
    planner_service.change_session_status.side_effect = complete
    planner_service.preview_plan.side_effect = lambda day, budget: preview_plan(
        snapshot, day, budget, preview_ref="sample-preview"
    )
    undo_service.undo.side_effect = restore

    assert dashboard.refresh()
    assert planner.load_rankings(1) and planner.preview_plan(DAY) is not None
    assert planner.ranked_topics[0].mastery_percent is None
    assert dashboard.summary.average_mastery_percent is None
    assert assessments.record_assessment_result(1, "Sample quiz", DAY, 0) == Saved(score(1, 1, 0))
    assert dashboard.summary.average_mastery_percent == 0
    assert dashboard.summary.high_risk_topic_count == 1 and planner.preview is None
    assert planner.ranked_topics[0].mastery_percent == 0
    assert assessments.results == (score(1, 1, 0),)

    assessment_service.record_assessment_result.side_effect = ConflictError("Duplicate attempt.")
    assert assessments.record_assessment_result(1, "Sample quiz", DAY, 90) is None
    assert dashboard_service.get_dashboard.call_count == 2

    saved = planner.change_session_status(STARTED.session_id, SessionStatus.COMPLETED, 25)
    assert saved.undo_id == 12 and dashboard.summary.completed_study_minutes == 25
    assert dashboard.summary.completed_session_count == 1
    assert dashboard.dashboard.reserved_minutes == 25
    assert undo.undo(12) == UndoReceipt(12, {UndoEntity.STUDY_SESSION: (STARTED.session_id,)})
    assert dashboard.summary.completed_study_minutes == 0
    assert dashboard.summary.in_progress_session_count == 1
    assert dashboard.dashboard.reserved_minutes == 30
    assert dashboard_service.get_dashboard.call_count == 4
