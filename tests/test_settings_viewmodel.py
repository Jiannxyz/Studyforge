"""Verify Settings and Planner integration through approved application service ports."""

from datetime import UTC, date
from unittest.mock import Mock

import pytest

from services.academic_contracts import (
    CourseView,
    PreferencesInput,
    PreferencesView,
    StudySessionView,
    TopicRecord,
)
from services.application_errors import PersistenceError
from services.planner_port import PlannerService
from services.planning_adapter import AcademicSnapshot, preview_plan
from services.preferences_port import PreferencesService
from viewmodels.app_state import AcademicState
from viewmodels.planner import PlannerViewModel
from viewmodels.settings import SettingsViewModel

DAY = date(2026, 12, 4)
DEFAULT = PreferencesView()
SAVED = PreferencesView(75, "dark")


@pytest.fixture
def preferences_service():
    service = Mock(spec=PreferencesService)
    service.get_preferences.return_value = DEFAULT
    return service


@pytest.fixture
def planner_service():
    course = CourseView(course_id=1, code="SAMPLE", name="Sample course")
    topics = (
        TopicRecord(course_id=1, topic_id=1, title="Retrieval practice"),
        TopicRecord(course_id=1, topic_id=2, title="Spacing"),
    )
    reserved = StudySessionView(session_id=1, topic_id=1, scheduled_date=DAY, planned_minutes=20)
    snapshot = AcademicSnapshot(DAY, UTC, (course,), topics, (), (reserved,))
    service = Mock(spec=PlannerService)
    service.preview_plan.side_effect = lambda day, budget: preview_plan(
        snapshot, day, budget, preview_ref="sample-preview"
    )
    return service


def test_load_defaults_and_stage_reset_until_explicit_save(preferences_service):
    state = AcademicState()
    received = Mock()
    state.subscribe_preferences(received)
    settings = SettingsViewModel(preferences_service, academic_state=state)
    assert settings.daily_budget_minutes == 120 and settings.theme == "system"
    assert not settings.has_unsaved_changes

    def get_preferences():
        assert settings.is_loading
        return DEFAULT

    preferences_service.get_preferences.side_effect = get_preferences
    assert settings.load_preferences() is DEFAULT
    received.assert_called_once_with(DEFAULT)
    preferences_service.get_preferences.side_effect = None
    preferences_service.get_preferences.return_value = SAVED
    assert settings.load_preferences() is SAVED
    assert settings.confirmed_preferences == SAVED and not settings.is_loading

    settings.reset_to_defaults()
    assert settings.has_unsaved_changes and settings.daily_budget_minutes == 120
    assert settings.theme == "system" and state.preferences == SAVED
    preferences_service.save_preferences.assert_not_called()
    preferences_service.save_preferences.return_value = DEFAULT
    assert settings.save_preferences() is DEFAULT
    preferences_service.save_preferences.assert_called_once_with(PreferencesInput())
    assert settings.last_saved is DEFAULT and not settings.has_unsaved_changes
    assert received.call_count == 3


def test_invalid_and_failed_saves_keep_draft_and_confirmed_settings(preferences_service):
    state = AcademicState()
    settings = SettingsViewModel(preferences_service, academic_state=state)
    preferences_service.get_preferences.return_value = SAVED
    assert settings.load_preferences() is SAVED
    listener = Mock()
    state.subscribe_preferences(listener)
    settings.daily_budget_minutes = True
    assert settings.save_preferences() is None
    assert "daily budget" in settings.save_error
    preferences_service.save_preferences.assert_not_called()
    settings.daily_budget_minutes = 60
    settings.theme = "sepia"
    assert settings.save_preferences() is None
    assert "theme" in settings.save_error
    preferences_service.save_preferences.assert_not_called()

    def fail(draft):
        assert settings.is_saving and draft == PreferencesInput(60, "light")
        raise PersistenceError("The settings could not be saved.")

    settings.theme = "light"
    preferences_service.save_preferences.side_effect = fail
    assert settings.save_preferences() is None
    assert settings.save_error == "The settings could not be saved."
    assert not settings.is_saving and settings.has_unsaved_changes
    assert settings.confirmed_preferences is state.preferences is SAVED
    assert (settings.daily_budget_minutes, settings.theme) == (60, "light")
    assert settings.last_saved is None
    listener.assert_not_called()

    preferences_service.get_preferences.side_effect = PersistenceError("Could not read settings.")
    assert settings.load_preferences() is None
    assert settings.load_error == "Could not read settings."
    assert not settings.is_loading and settings.has_unsaved_changes
    assert settings.confirmed_preferences is SAVED
    listener.assert_not_called()


def test_planner_loads_confirmed_budget_and_preserves_temporary_overrides(
    preferences_service, planner_service
):
    state = AcademicState()
    settings = SettingsViewModel(preferences_service, academic_state=state)
    preferences_service.get_preferences.return_value = SAVED
    assert settings.load_preferences() is SAVED
    planner = PlannerViewModel(planner_service, academic_state=state)
    assert planner.default_budget_minutes == 75
    default_preview = planner.preview_plan(DAY)
    assert default_preview.budget_minutes == 75
    assert default_preview.reserved_minutes == 20 and default_preview.available_minutes == 55

    overridden = planner.preview_plan(DAY, 45)
    assert overridden.budget_minutes == 45 and overridden.available_minutes == 25
    assert settings.confirmed_preferences is state.preferences is SAVED
    preferences_service.save_preferences.assert_not_called()

    settings.daily_budget_minutes = 100
    preferences_service.save_preferences.return_value = PreferencesView(100, "dark")
    assert settings.save_preferences() == PreferencesView(100, "dark")
    assert planner.default_budget_minutes == 100 and planner.preview is overridden
    assert planner.preview_plan(DAY).available_minutes == 80
    planner_service.save_plan.assert_not_called()


def test_only_confirmed_default_budget_changes_invalidate_default_previews(
    preferences_service, planner_service
):
    state = AcademicState()
    settings = SettingsViewModel(preferences_service, academic_state=state)
    planner = PlannerViewModel(planner_service, academic_state=state)
    theme_listener = Mock()
    state.subscribe_preferences(theme_listener)
    settings.load_preferences()
    original = planner.preview_plan(DAY)

    settings.theme = "light"
    theme_only = PreferencesView(120, "light")
    preferences_service.save_preferences.return_value = theme_only
    assert settings.save_preferences() is theme_only
    assert planner.preview is original
    assert settings.save_preferences() is theme_only
    assert theme_listener.call_count == 2

    settings.daily_budget_minutes = 0
    preferences_service.save_preferences.side_effect = PersistenceError("Save failed.")
    assert settings.save_preferences() is None
    assert theme_listener.call_count == 2 and planner.preview is original

    preferences_service.save_preferences.side_effect = None
    preferences_service.save_preferences.return_value = PreferencesView(0, "light")
    settings.save_preferences()
    assert theme_listener.call_count == 3
    assert planner.preview is None and planner.default_budget_minutes == 0
    assert planner.preview_plan(DAY).budget_minutes == 0
    assert not planner.can_save
    planner.close()
    state.update_preferences(PreferencesView(1440, "light"))
    assert planner.default_budget_minutes == 0


def test_default_budget_update_during_preview_discards_in_flight_result(
    preferences_service, planner_service
):
    state = AcademicState()
    settings = SettingsViewModel(preferences_service, academic_state=state)
    planner = PlannerViewModel(planner_service, academic_state=state)
    real_preview = planner_service.preview_plan.side_effect

    def changes_while_loading(day, budget):
        settings.daily_budget_minutes = 75
        preferences_service.save_preferences.return_value = PreferencesView(75)
        settings.save_preferences()
        return real_preview(day, budget)

    planner_service.preview_plan.side_effect = changes_while_loading
    assert planner.preview_plan(DAY) is None
    assert planner.preview_error == "Planning data changed. Generate a new preview."
    assert planner.default_budget_minutes == 75 and not planner.is_previewing
