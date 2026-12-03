"""Exercise shared undo and academic refreshes through test-only application services."""

from dataclasses import replace
from datetime import UTC, date, datetime
from unittest.mock import Mock

import pytest

from services.academic_contracts import (
    AssessmentResultView,
    CourseView,
    DeleteReceipt,
    Saved,
    SessionStatus,
    StudySessionView,
    TopicView,
    UndoEntity,
    UndoReceipt,
    UndoSummary,
)
from services.application_errors import ConflictError, NotFoundError, PersistenceError
from services.assessment_port import AssessmentService
from services.course_port import CourseService
from services.learning_engine import LearningRisk
from services.planner_port import PlannerService
from services.planning_adapter import AcademicSnapshot, preview_plan, rank_topics
from services.topic_port import TopicService
from services.undo_port import UndoService
from viewmodels.app_state import AcademicChange, AcademicState
from viewmodels.assessments import AssessmentsViewModel
from viewmodels.courses import CoursesViewModel
from viewmodels.planner import PlannerViewModel
from viewmodels.topics import TopicsViewModel
from viewmodels.undo import UndoViewModel

DAY = date(2026, 12, 4)
NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)
ACTION = UndoSummary(12, "Restore assessment", "Practice quiz", NOW)
OLDER = UndoSummary(11, "Restore course", "Sample course", NOW)
COURSE = CourseView(course_id=1, code="SAMPLE", name="Sample course")
TOPIC = TopicView(
    topic_id=2, course_id=1, title="Recall", mastery_percent=None, risk_level=LearningRisk.MODERATE
)
RESULT = AssessmentResultView(
    result_id=3, topic_id=2, assessment_name="Practice quiz", attempted_on=DAY, score_percent=90
)
SESSION = StudySessionView(session_id=4, topic_id=2, scheduled_date=DAY, planned_minutes=30)
SNAPSHOT = AcademicSnapshot(DAY, UTC, (COURSE,), (TOPIC,), (), ())
PREVIEW = preview_plan(SNAPSHOT, DAY, 120, preview_ref="sample-preview")


@pytest.fixture
def service():
    undo_service = Mock(spec=UndoService)
    undo_service.list_available_undo.return_value = [ACTION, OLDER]
    undo_service.undo.return_value = UndoReceipt(12, {UndoEntity.ASSESSMENT_RESULT: (3,)})
    return undo_service


def test_available_actions_come_from_service_on_first_load_and_after_an_offer(service):
    undo = UndoViewModel(service)

    def available():
        assert undo.is_loading
        return [ACTION, OLDER]

    service.list_available_undo.side_effect = available
    assert undo.load_available()
    assert undo.available_actions == (ACTION, OLDER)
    assert undo.recent_undo_id is None and not undo.is_loading
    undo.offer_undo(None)
    service.list_available_undo.assert_called_once_with()

    service.list_available_undo.side_effect = PersistenceError("Could not load undo actions.")
    undo.offer_undo(ACTION.undo_id)
    assert undo.recent_undo_id == ACTION.undo_id
    assert undo.available_actions == (ACTION, OLDER)
    assert undo.list_error == "Could not load undo actions."
    assert not undo.is_loading


def test_success_is_retained_after_refresh_failure_and_duplicate_request_is_ignored(service):
    state = AcademicState()
    undo = UndoViewModel(service, academic_state=state)
    changes = Mock()
    applied = Mock()
    state.subscribe(changes)
    state.subscribe_undo_applied(applied)
    undo.offer_undo(12)
    receipt = UndoReceipt(12, {UndoEntity.ASSESSMENT_RESULT: (3,)})

    def execute(undo_id):
        assert undo.is_undoing and undo_id == 12
        assert undo.undo(undo_id) is None
        assert undo.undo_error is None
        return receipt

    service.undo.side_effect = execute
    service.list_available_undo.side_effect = PersistenceError("Could not refresh undo list.")
    assert undo.undo(12) is receipt
    service.undo.assert_called_once_with(12)
    assert undo.last_undo is receipt
    assert undo.available_actions == (OLDER,) and undo.recent_undo_id is None
    assert undo.list_error == "Could not refresh undo list."
    assert undo.undo_error is None and not undo.is_undoing
    changes.assert_called_once_with(AcademicChange.UNDO_APPLIED)
    applied.assert_called_once_with(receipt)


@pytest.mark.parametrize(
    ("error", "expected", "actions"),
    [
        (NotFoundError("Already consumed."), "This undo action is no longer available.", (OLDER,)),
        (
            ConflictError("A later edit prevents restoration."),
            "A later edit prevents restoration.",
            (ACTION, OLDER),
        ),
        (
            PersistenceError("Could not restore the record."),
            "Could not restore the record.",
            (ACTION, OLDER),
        ),
    ],
)
def test_failed_undo_reports_service_outcome_without_notifications(
    service, error, expected, actions
):
    state = AcademicState()
    changes = Mock()
    state.subscribe(changes)
    undo = UndoViewModel(service, academic_state=state)
    undo.offer_undo(12)
    service.undo.side_effect = error

    assert undo.undo(12) is None
    assert undo.undo_error == expected and not undo.is_undoing
    assert undo.available_actions == actions and undo.last_undo is None
    assert undo.recent_undo_id == (12 if ACTION in actions else None)
    changes.assert_not_called()
    service.list_available_undo.assert_called_once_with()


def test_invalid_or_absent_reference_does_not_call_service(service):
    undo = UndoViewModel(service)
    undo.offer_undo(None)
    assert undo.undo(True) is None
    assert undo.undo_error == "Choose an available undo action."
    assert undo.undo(0) is None
    assert not undo.is_undoing and undo.recent_undo_id is None
    service.undo.assert_not_called()
    service.list_available_undo.assert_not_called()


def test_all_four_delete_commands_offer_service_refs_and_refresh_their_lists(service):
    state = AcademicState()
    undo = UndoViewModel(service, academic_state=state)
    courses = Mock(spec=CourseService)
    topics = Mock(spec=TopicService)
    assessments = Mock(spec=AssessmentService)
    planner = Mock(spec=PlannerService)
    courses_vm = CoursesViewModel(courses, academic_state=state)
    topics_vm = TopicsViewModel(topics, academic_state=state)
    assessments_vm = AssessmentsViewModel(assessments, academic_state=state)
    planner_vm = PlannerViewModel(planner, academic_state=state)
    courses.list_courses.return_value = [COURSE]
    topics.list_topics.return_value = [TOPIC]
    assessments.list_assessment_results.return_value = [RESULT]
    planner.list_sessions.return_value = [SESSION]
    assert courses_vm.load_courses("sample")
    assert topics_vm.load_topics(1, "recall")
    assert assessments_vm.load_results(2, "practice")
    assert planner_vm.load_sessions(DAY, 2, SessionStatus.PLANNED)

    commands = (
        (1, courses_vm.delete_course, courses.delete_course, courses.list_courses),
        (2, topics_vm.delete_topic, topics.delete_topic, topics.list_topics),
        (
            3,
            assessments_vm.delete_assessment_result,
            assessments.delete_assessment_result,
            assessments.list_assessment_results,
        ),
        (4, planner_vm.delete_session, planner.delete_session, planner.list_sessions),
    )
    for record_id, delete, request, reload in commands:
        receipt = DeleteReceipt(record_id, 10 + record_id)
        service.list_available_undo.return_value = [replace(ACTION, undo_id=receipt.undo_id)]
        request.return_value = receipt
        reload.return_value = []
        assert delete(record_id) is receipt
        request.assert_called_once_with(record_id)
        assert undo.recent_undo_id == receipt.undo_id

    assert courses_vm.last_deleted == DeleteReceipt(1, 11)
    assert topics_vm.last_deleted == DeleteReceipt(2, 12)
    assert assessments_vm.last_deleted == DeleteReceipt(3, 13)
    assert planner_vm.last_session_delete == DeleteReceipt(4, 14)
    assert not any(
        (courses_vm.courses, topics_vm.topics, assessments_vm.results, planner_vm.sessions)
    )
    assert service.list_available_undo.call_count == 4
    planner.delete_session.side_effect = ConflictError("A replacement depends on this session.")
    assert planner_vm.delete_session(4) is None
    assert planner_vm.session_save_error == "A replacement depends on this session."
    assert service.list_available_undo.call_count == 4


def test_only_service_confirmed_refs_from_session_saves_are_offered(service):
    state = AcademicState()
    undo = UndoViewModel(service, academic_state=state)
    planner = Mock(spec=PlannerService)
    planner.list_sessions.return_value = []
    planner.create_session.return_value = Saved(SESSION)
    planner_vm = PlannerViewModel(planner, academic_state=state)
    assert planner_vm.create_session(2, DAY, 30) == Saved(SESSION)
    service.list_available_undo.assert_not_called()
    assert undo.recent_undo_id is None

    moved = Saved(replace(SESSION, planned_minutes=45), undo_id=12)
    planner.reschedule_session.return_value = moved
    assert planner_vm.reschedule_session(4, DAY, 45) is moved
    assert undo.recent_undo_id == 12
    started = Saved(replace(moved.record, status=SessionStatus.IN_PROGRESS), undo_id=13)
    service.list_available_undo.return_value = [replace(ACTION, undo_id=13), ACTION, OLDER]
    planner.change_session_status.return_value = started
    assert planner_vm.change_session_status(4, SessionStatus.IN_PROGRESS) is started
    assert planner_vm.last_session_save is started
    assert undo.recent_undo_id == 13
    assert service.list_available_undo.call_count == 2
    undo.close()
    planner_vm.reschedule_session(4, DAY, 45)
    assert service.list_available_undo.call_count == 2


def test_confirmed_undo_refreshes_loaded_records_and_metrics_and_invalidates_preview(service):
    state = AcademicState()
    undo = UndoViewModel(service, academic_state=state)
    courses = Mock(spec=CourseService)
    topics = Mock(spec=TopicService)
    assessments = Mock(spec=AssessmentService)
    planner = Mock(spec=PlannerService)
    courses.list_courses.return_value = []
    topics.list_topics.return_value = [TOPIC]
    topics.get_topic.return_value = TOPIC
    assessments.list_assessment_results.return_value = []
    planner.list_sessions.return_value = [SESSION]
    planner.get_session.return_value = SESSION
    planner.rank_topics.return_value = rank_topics(SNAPSHOT)
    planner.preview_plan.return_value = PREVIEW

    courses_vm = CoursesViewModel(courses, academic_state=state)
    topics_vm = TopicsViewModel(topics, academic_state=state)
    assessments_vm = AssessmentsViewModel(assessments, academic_state=state)
    planner_vm = PlannerViewModel(planner, academic_state=state)
    assert courses_vm.load_courses("sample")
    assert topics_vm.load_topics(1, "recall") and topics_vm.load_topic(2) == TOPIC
    assert assessments_vm.load_results(2, "practice")
    assert planner_vm.load_sessions(DAY, 2, SessionStatus.PLANNED)
    assert planner_vm.load_session(4) == SESSION
    assert planner_vm.load_rankings(1) and planner_vm.preview_plan(DAY) is PREVIEW

    service.undo.side_effect = ConflictError("Record changed.")
    assert undo.undo(12) is None
    assert planner_vm.preview is PREVIEW
    courses.list_courses.assert_called_once_with("sample")
    planner.rank_topics.assert_called_once_with(1)

    service.undo.side_effect = None
    receipt = UndoReceipt(
        12,
        {
            UndoEntity.COURSE: (1,),
            UndoEntity.TOPIC: (2,),
            UndoEntity.ASSESSMENT_RESULT: (3,),
            UndoEntity.STUDY_SESSION: (4,),
        },
    )
    service.undo.return_value = receipt
    service.list_available_undo.return_value = [OLDER]
    courses.list_courses.return_value = [COURSE]
    mastered = replace(TOPIC, mastery_percent=90, risk_level=LearningRisk.ON_TRACK)
    topics.list_topics.return_value = [mastered]
    topics.get_topic.return_value = mastered
    assessments.list_assessment_results.return_value = [RESULT]
    planner.list_sessions.side_effect = PersistenceError("Could not refresh session history.")
    planner.get_session.side_effect = NotFoundError("Replacement withdrawn.")
    planner.rank_topics.return_value = rank_topics(replace(SNAPSHOT, results=(RESULT,)))

    assert undo.undo(12) is receipt and undo.last_undo is receipt
    assert courses_vm.courses == (COURSE,)
    assert topics_vm.topics == (mastered,) and topics_vm.selected_topic == mastered
    assert assessments_vm.results == (RESULT,)
    assert planner_vm.sessions == (SESSION,) and planner_vm.selected_session is None
    assert planner_vm.session_error == "Could not refresh session history."
    planner.list_sessions.assert_called_with(on_date=DAY, topic_id=2, status=SessionStatus.PLANNED)
    assert planner_vm.ranked_topics[0].mastery_percent == 90
    assert planner_vm.preview is None
