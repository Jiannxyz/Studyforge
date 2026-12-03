"""Headless tests for Courses ViewModel commands and feedback."""

from dataclasses import replace
from unittest.mock import Mock

import pytest

from services.academic_contracts import CourseDraft, CourseView, DeleteReceipt, Saved
from services.application_errors import ConflictError, NotFoundError, PersistenceError
from services.course_port import CourseService
from viewmodels.courses import CoursesViewModel

COURSE = CourseView(course_id=4, code="DEMO-101", name="Foundations of Learning")
OTHER = CourseView(course_id=2, code="DEMO-102", name="Practice Methods")


@pytest.fixture
def service() -> Mock:
    return Mock(spec=CourseService)


def test_load_and_search_follow_service_order_and_distinguish_empty_results(service):
    viewmodel = CoursesViewModel(service)
    assert not viewmodel.has_loaded and not viewmodel.is_empty

    def list_courses(search):
        assert viewmodel.is_loading
        return [OTHER, COURSE] if search == "" else []

    service.list_courses.side_effect = list_courses
    assert viewmodel.load_courses()
    assert viewmodel.courses == (OTHER, COURSE)
    assert viewmodel.has_loaded and not viewmodel.is_empty and not viewmodel.is_loading

    assert viewmodel.load_courses("no match")
    service.list_courses.assert_called_with("no match")
    assert viewmodel.search == "no match"
    assert viewmodel.is_empty and viewmodel.list_error is None
    assert viewmodel.load_courses("")
    assert viewmodel.courses == (OTHER, COURSE)


def test_failed_search_preserves_confirmed_rows_and_query(service):
    viewmodel = CoursesViewModel(service)
    service.list_courses.side_effect = (
        [COURSE],
        PersistenceError("Course search is temporarily unavailable."),
        [],
    )

    assert viewmodel.load_courses("learning")
    assert not viewmodel.load_courses("methods")
    assert viewmodel.courses == (COURSE,)
    assert viewmodel.search == "learning"
    assert viewmodel.list_error == "Course search is temporarily unavailable."
    assert not viewmodel.is_loading
    assert viewmodel.load_courses("methods")
    assert viewmodel.is_empty and viewmodel.list_error is None


def test_invalid_draft_reports_validation_before_calling_service(service):
    viewmodel = CoursesViewModel(service)

    assert viewmodel.create_course(" ", "Foundations of Learning") is None
    assert "course code" in viewmodel.save_error
    assert not viewmodel.is_saving
    service.create_course.assert_not_called()
    service.list_courses.assert_not_called()


def test_successful_create_returns_service_receipt_and_refreshes_current_query(service):
    viewmodel = CoursesViewModel(service)
    receipt = Saved(record=COURSE, undo_id=9)
    service.list_courses.side_effect = ([], [COURSE])
    assert viewmodel.load_courses("foundations")

    def create_course(draft):
        assert viewmodel.is_saving
        assert draft == CourseDraft(code="DEMO-101", name="Foundations of Learning")
        return receipt

    service.create_course.side_effect = create_course
    assert viewmodel.create_course(" DEMO-101 ", " Foundations of Learning ") is receipt
    service.list_courses.assert_called_with("foundations")
    assert viewmodel.courses == (COURSE,)
    assert viewmodel.list_error is None and viewmodel.save_error is None
    assert not viewmodel.is_loading and not viewmodel.is_saving


@pytest.mark.parametrize(
    "error",
    [ConflictError("Course code already exists."), PersistenceError("Saving is unavailable.")],
)
def test_rejected_save_preserves_current_list(service, error):
    viewmodel = CoursesViewModel(service)
    service.list_courses.return_value = [COURSE]
    assert viewmodel.load_courses("learning")
    service.create_course.side_effect = error

    assert viewmodel.create_course("DEMO-102", "Practice Methods") is None
    assert viewmodel.courses == (COURSE,) and viewmodel.search == "learning"
    assert viewmodel.save_error == str(error) and viewmodel.list_error is None
    assert not viewmodel.is_saving
    service.list_courses.assert_called_once_with("learning")


def test_refresh_failure_keeps_save_receipt_and_retry_only_reloads_rows(service):
    viewmodel = CoursesViewModel(service)
    receipt = Saved(record=OTHER)
    service.create_course.return_value = receipt
    service.list_courses.side_effect = (
        [COURSE],
        PersistenceError("Could not refresh courses."),
        [COURSE, OTHER],
    )
    assert viewmodel.load_courses("demo")

    assert viewmodel.create_course("DEMO-102", "Practice Methods") is receipt
    assert viewmodel.courses == (COURSE,)
    assert viewmodel.search == "demo"
    assert viewmodel.save_error is None
    assert viewmodel.list_error == "Could not refresh courses."
    assert not viewmodel.is_loading and not viewmodel.is_saving

    assert viewmodel.load_courses()
    assert viewmodel.courses == (COURSE, OTHER)
    assert viewmodel.list_error is None
    service.create_course.assert_called_once()


def test_course_details_follow_service_and_preserve_selection_on_failure(service):
    viewmodel = CoursesViewModel(service)

    def get_course(course_id):
        assert viewmodel.is_loading_detail and course_id == COURSE.course_id
        return COURSE

    service.get_course.side_effect = get_course
    assert viewmodel.load_course(COURSE.course_id) is COURSE
    assert viewmodel.selected_course is COURSE and not viewmodel.is_loading_detail
    service.get_course.side_effect = NotFoundError("Course is unavailable.")
    assert viewmodel.load_course(99) is None
    assert viewmodel.selected_course is COURSE
    assert viewmodel.detail_error == "Course is unavailable."
    assert not viewmodel.is_loading_detail


def test_confirmed_update_refreshes_selected_details_and_delete_clears_selection(service):
    viewmodel = CoursesViewModel(service)
    service.get_course.return_value = COURSE
    assert viewmodel.load_course(COURSE.course_id) is COURSE
    revised = replace(COURSE, name="Revised course")
    receipt = Saved(revised)
    service.update_course.return_value = receipt
    service.list_courses.side_effect = PersistenceError("Could not refresh courses.")
    assert viewmodel.update_course(COURSE.course_id, COURSE.code, revised.name) is receipt
    assert viewmodel.selected_course is revised
    assert viewmodel.save_error is None and viewmodel.detail_error is None
    assert viewmodel.list_error == "Could not refresh courses."

    service.delete_course.side_effect = ConflictError("Course has active topics.")
    assert viewmodel.delete_course(COURSE.course_id) is None
    assert viewmodel.selected_course is revised
    service.delete_course.side_effect = None
    service.delete_course.return_value = DeleteReceipt(COURSE.course_id, 12)
    assert viewmodel.delete_course(COURSE.course_id) == DeleteReceipt(COURSE.course_id, 12)
    assert viewmodel.selected_course is None
