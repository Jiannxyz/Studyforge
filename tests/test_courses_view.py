"""Headless Flet tests for the Courses screen and its ViewModel wiring."""

from unittest.mock import Mock

import flet as ft
import pytest

from services.academic_contracts import CourseDraft, CourseView, Saved
from services.application_errors import ConflictError, PersistenceError
from services.course_port import CourseService
from viewmodels.courses import CoursesViewModel
from views.courses import build_courses_view

COURSE = CourseView(
    course_id=7,
    code="DEMO-101",
    name="Foundations of Learning",
    description="Practice and review",
)


@pytest.fixture
def service() -> Mock:
    service = Mock(spec=CourseService)
    service.list_courses.return_value = [COURSE]
    return service


@pytest.fixture(autouse=True)
def headless_update(monkeypatch):
    monkeypatch.setattr(ft.Column, "update", lambda self: None)


def _sections(view: ft.Column) -> tuple[ft.Column, ft.Column]:
    listing, form = view.controls[-1].controls
    return listing, form.content


def test_initial_list_renders_course_details_and_responsive_columns(service):
    view = build_courses_view(CoursesViewModel(service))
    listing, _ = _sections(view)
    form_panel = view.controls[-1].controls[1]

    service.list_courses.assert_called_once_with("")
    assert listing.col == {"xs": 12, "md": 7}
    assert form_panel.col == {"xs": 12, "md": 5}
    details = listing.controls[-1].controls[0].content.controls
    assert [detail.value for detail in details] == [
        "DEMO-101",
        "Foundations of Learning",
        "Practice and review",
    ]


def test_enter_and_search_button_forward_input_and_show_no_matches(service):
    view = build_courses_view(CoursesViewModel(service))
    listing, _ = _sections(view)
    search, button = listing.controls[0].controls
    results = listing.controls[-1]
    service.list_courses.return_value = []

    search.value = "no match"
    search.on_submit(None)
    service.list_courses.assert_called_with("no match")
    assert results.controls[0].value == "No courses match your search."

    service.list_courses.return_value = [COURSE]
    search.value = "demo-101"
    button.on_click(None)
    service.list_courses.assert_called_with("demo-101")
    assert results.controls[0].content.controls[0].value == "DEMO-101"


def test_failed_search_keeps_previous_results_and_displays_error(service):
    view = build_courses_view(CoursesViewModel(service))
    listing, _ = _sections(view)
    search = listing.controls[0].controls[0]
    feedback, results = listing.controls[1:]
    service.list_courses.side_effect = PersistenceError("Could not search courses.")

    search.value = "learning"
    search.on_submit(None)

    assert feedback.visible and feedback.value == "Could not search courses."
    assert results.controls[0].content.controls[0].value == "DEMO-101"


def test_invalid_course_shows_feedback_and_preserves_form(service):
    view = build_courses_view(CoursesViewModel(service))
    _, form = _sections(view)
    _, code, name, description, save, feedback = form.controls
    name.value = "Foundations of Learning"
    description.value = "Keep these notes"

    save.on_click(None)

    assert feedback.visible and "course code" in feedback.value
    assert name.value == "Foundations of Learning"
    assert description.value == "Keep these notes"
    assert not code.disabled and not save.disabled
    service.create_course.assert_not_called()


def test_successful_create_forwards_draft_clears_form_and_displays_course(service):
    service.list_courses.side_effect = ([], [COURSE])
    service.create_course.return_value = Saved(record=COURSE)
    view = build_courses_view(CoursesViewModel(service))
    listing, form = _sections(view)
    _, code, name, description, save, feedback = form.controls
    assert listing.controls[-1].controls[0].value == "No courses yet. Add your first course."
    code.value = COURSE.code
    name.value = COURSE.name
    description.value = COURSE.description

    save.on_click(None)

    service.create_course.assert_called_once_with(
        CourseDraft(code=COURSE.code, name=COURSE.name, description=COURSE.description)
    )
    assert code.value == name.value == description.value == ""
    assert feedback.visible and feedback.value == "Saved DEMO-101."
    assert listing.controls[-1].controls[0].content.controls[0].value == COURSE.code


def test_duplicate_code_displays_service_error_and_keeps_form(service):
    service.create_course.side_effect = ConflictError("That course code already exists.")
    view = build_courses_view(CoursesViewModel(service))
    _, form = _sections(view)
    _, code, name, _, save, feedback = form.controls
    code.value, name.value = COURSE.code, COURSE.name

    save.on_click(None)

    assert feedback.visible and feedback.value == "That course code already exists."
    assert (code.value, name.value) == (COURSE.code, COURSE.name)


def test_save_and_refresh_feedback_are_shown_separately(service):
    service.list_courses.side_effect = ([], PersistenceError("Could not refresh courses."))
    service.create_course.return_value = Saved(record=COURSE)
    view = build_courses_view(CoursesViewModel(service))
    listing, form = _sections(view)
    _, code, name, _, save, save_feedback = form.controls
    code.value, name.value = COURSE.code, COURSE.name

    save.on_click(None)

    assert save_feedback.visible and save_feedback.value == "Saved DEMO-101."
    list_feedback = listing.controls[1]
    assert list_feedback.visible and list_feedback.value == "Could not refresh courses."
    assert code.value == name.value == ""
    assert not view.controls[1].visible and not save.disabled
    service.create_course.assert_called_once()
