"""Exercise assessment screen state and shared notifications through service doubles."""

from dataclasses import replace
from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from services.academic_contracts import (
    AssessmentResultDraft,
    AssessmentResultView,
    PlanAllocation,
    PlanPreview,
    Saved,
)
from services.academic_workflow import validate_assessment_date
from services.application_errors import ConflictError, NotFoundError, PersistenceError
from services.assessment_port import AssessmentService
from services.planner_port import PlannerService
from viewmodels.app_state import AcademicChange, AcademicState
from viewmodels.assessments import AssessmentsViewModel
from viewmodels.planner import PlannerViewModel

DAY = date(2026, 12, 4)
FIRST = AssessmentResultView(
    result_id=11, topic_id=4, assessment_name="Practice Quiz", attempted_on=DAY, score_percent=0
)
RETAKE = replace(FIRST, result_id=12, attempt_no=2, score_percent=100)
CORRECTED = replace(FIRST, score_percent=90)


@pytest.fixture
def service():
    mock = Mock(spec=AssessmentService)
    mock.list_assessment_results.return_value = [FIRST]
    mock.get_assessment_result.return_value = FIRST
    return mock


def test_topic_search_details_and_errors_preserve_last_confirmed_state(service):
    vm = AssessmentsViewModel(service)
    assert not vm.is_empty

    def list_results(topic_id, search):
        assert vm.is_loading
        assert (topic_id, search) == (4, "quiz")
        return [FIRST]

    def get_detail(result_id):
        assert vm.is_loading_detail and result_id == 11
        return FIRST

    service.list_assessment_results.side_effect = list_results
    service.get_assessment_result.side_effect = get_detail
    assert vm.load_results(4, "quiz")
    assert vm.load_result(11) == FIRST
    assert vm.results == (FIRST,)

    service.list_assessment_results.side_effect = PersistenceError("Could not read history.")
    service.get_assessment_result.side_effect = NotFoundError("Attempt is unavailable.")
    assert not vm.load_results(9, "missing")
    assert vm.load_result(99) is None
    assert (vm.topic_id, vm.search, vm.results, vm.selected_result) == (4, "quiz", (FIRST,), FIRST)
    assert vm.list_error == "Could not read history."
    assert vm.detail_error == "Attempt is unavailable."
    assert not vm.is_loading and not vm.is_loading_detail

    service.list_assessment_results.side_effect = None
    service.list_assessment_results.return_value = []
    assert vm.load_results(9)
    assert vm.is_empty and vm.selected_result is None
    assert vm.list_error is vm.detail_error is None


def test_record_retake_and_correction_refresh_history_and_publish_changes(service):
    state = AcademicState()
    changes = []
    state.subscribe(changes.append)
    vm = AssessmentsViewModel(service, academic_state=state)
    service.record_assessment_result.return_value = Saved(FIRST)
    service.record_retake.return_value = Saved(RETAKE)
    assert vm.record_assessment_result(4, " Practice Quiz ", DAY, 0) == Saved(FIRST)
    service.record_assessment_result.assert_called_once_with(
        4, AssessmentResultDraft(assessment_name="Practice Quiz", attempted_on=DAY, score_percent=0)
    )
    assert vm.results == (FIRST,)
    assert vm.load_result(11) == FIRST
    assert vm.load_results(4, "quiz")

    service.list_assessment_results.return_value = [FIRST, RETAKE]
    assert vm.record_retake(FIRST.result_id, DAY, 100) == Saved(RETAKE)
    service.record_retake.assert_called_once_with(FIRST.result_id, DAY, 100)
    assert vm.results == (FIRST, RETAKE)
    service.list_assessment_results.assert_called_with(4, "quiz")

    def correct(result_id, draft):
        assert vm.is_saving
        assert result_id == FIRST.result_id and draft.score_percent == 90
        return Saved(CORRECTED)

    service.update_assessment_result.side_effect = correct
    service.list_assessment_results.return_value = [CORRECTED, RETAKE]
    assert vm.update_assessment_result(11, "Practice Quiz", DAY, 90, 1) == Saved(CORRECTED)
    assert vm.results == (CORRECTED, RETAKE)
    assert vm.selected_result == CORRECTED
    assert vm.last_saved == Saved(CORRECTED) and not vm.is_saving
    assert changes == [AcademicChange.ASSESSMENTS_CHANGED] * 3


def test_failed_mutations_do_not_publish_or_refresh_and_keep_last_receipt(service):
    state = AcademicState()
    listener = Mock()
    state.subscribe(listener)
    vm = AssessmentsViewModel(service, academic_state=state)
    service.record_assessment_result.return_value = Saved(FIRST)
    assert vm.record_assessment_result(4, "Practice Quiz", DAY, 0) == Saved(FIRST)
    listener.reset_mock()
    service.list_assessment_results.reset_mock()
    service.record_assessment_result.reset_mock()

    assert vm.record_assessment_result(4, "Practice Quiz", DAY, float("nan")) is None
    service.record_assessment_result.assert_not_called()
    assert vm.save_error == "Score must be a finite percentage from 0 to 100."

    service.record_assessment_result.side_effect = lambda _, draft: validate_assessment_date(
        draft, as_of=DAY
    )
    assert vm.record_assessment_result(4, "Practice Quiz", DAY + timedelta(days=1), 99) is None
    assert "cannot be in the future" in vm.save_error

    service.update_assessment_result.side_effect = ConflictError("That attempt already exists.")
    assert vm.update_assessment_result(11, "Practice Quiz", DAY, 90, 2) is None
    assert vm.save_error == "That attempt already exists."
    assert vm.results == (FIRST,) and vm.last_saved == Saved(FIRST) and not vm.is_saving
    listener.assert_not_called()
    service.list_assessment_results.assert_not_called()


def test_confirmed_save_invalidates_planner_even_if_history_refresh_fails(service):
    state = AcademicState()
    listener = Mock()
    state.subscribe(listener)
    vm = AssessmentsViewModel(service, academic_state=state)
    assert vm.load_results(4, "quiz")
    planner_service = Mock(spec=PlannerService)
    planner_service.preview_plan.return_value = PlanPreview(
        preview_ref="sample-preview",
        as_of_date=DAY,
        plan_date=DAY,
        budget_minutes=120,
        reserved_minutes=0,
        available_minutes=120,
        allocated_minutes=120,
        unallocated_minutes=0,
        allocations=(PlanAllocation(4, "Retrieval practice", 120, 50, "Sample explanation"),),
    )
    planner = PlannerViewModel(planner_service, academic_state=state)
    assert planner.preview_plan(DAY) is not None and planner.can_save

    service.record_assessment_result.side_effect = ConflictError("That attempt already exists.")
    assert vm.record_assessment_result(4, "Practice Quiz", DAY, 100, attempt_no=2) is None
    assert planner.preview is not None and planner.can_save
    listener.assert_not_called()

    service.record_assessment_result.side_effect = None
    service.record_assessment_result.return_value = Saved(RETAKE)
    service.list_assessment_results.side_effect = PersistenceError("Could not refresh history.")
    assert vm.record_assessment_result(4, "Practice Quiz", DAY, 100, attempt_no=2) == Saved(RETAKE)
    assert vm.last_saved == Saved(RETAKE) and vm.save_error is None
    assert vm.list_error == "Could not refresh history."
    assert (vm.results, vm.topic_id, vm.search) == ((FIRST,), 4, "quiz")
    assert planner.preview is None and not planner.can_save
    planner_service.save_plan.assert_not_called()
    listener.assert_called_once_with(AcademicChange.ASSESSMENTS_CHANGED)
