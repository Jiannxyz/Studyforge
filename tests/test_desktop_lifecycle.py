"""Verify ordinary desktop composition with temporary SQLite and supplied service doubles."""

from dataclasses import replace
from datetime import UTC, date
from pathlib import Path
from unittest.mock import Mock

import flet as ft
import pytest

from data.repositories import CourseRepository
from data.sqlite_connection import sqlite_transaction
from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from main import main
from services.academic_contracts import (
    CourseDraft,
    PreferencesView,
    UndoEntity,
    UndoReceipt,
)
from services.account_port import AccountEntry, DesktopAccounts, WorkspaceServices
from services.application_errors import PersistenceError
from services.assessment_port import AssessmentService
from services.course_port import CourseService
from services.dashboard_port import DashboardService
from services.planner_port import PlannerService
from services.planning_adapter import AcademicSnapshot, dashboard_view
from services.preferences_port import PreferencesService
from services.topic_port import TopicService
from services.undo_port import UndoService
from viewmodels.assessments import AssessmentsViewModel
from viewmodels.courses import CoursesViewModel
from viewmodels.dashboard import DashboardViewModel
from viewmodels.planner import PlannerViewModel
from viewmodels.settings import SettingsViewModel
from viewmodels.topics import TopicsViewModel
from viewmodels.undo import UndoViewModel

DAY = date(2026, 12, 4)


@pytest.fixture
def services():
    return WorkspaceServices(
        courses=Mock(spec=CourseService),
        topics=Mock(spec=TopicService),
        assessments=Mock(spec=AssessmentService),
        planner=Mock(spec=PlannerService),
        preferences=Mock(spec=PreferencesService),
        undo=Mock(spec=UndoService),
        dashboard=Mock(spec=DashboardService),
    )


@pytest.fixture
def accounts(services):
    port = Mock(spec=DesktopAccounts)
    port.entry_route.return_value = AccountEntry.SIGN_IN
    port.workspace_services.return_value = services
    port.current_permissions.return_value = frozenset()
    return port


def test_default_shell_explains_missing_account_service_without_touching_storage(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    page = Mock(spec=ft.Page)
    page.window = ft.Window()
    main(page)
    assert page.add.call_args.args[1].value == "The StudyForge account service is unavailable."
    assert not (tmp_path / "studyforge.db").exists()

    lifecycle = DesktopLifecycle()
    assert lifecycle.phase is DesktopPhase.INITIALIZING
    assert lifecycle.start() is DesktopPhase.STARTUP_FAILED
    assert lifecycle.accounts is lifecycle.workspace is lifecycle.open_workspace() is None


def test_factory_sees_original_path_before_schema_and_entry_runs_after_initialization(
    accounts, tmp_path, monkeypatch
):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    path = tmp_path / "studyforge.db"
    observed_files = []

    def factory(database: Path):
        assert database == path
        observed_files.append(database.exists())
        return accounts

    def entry():
        assert path.is_file()
        with sqlite_transaction(path) as connection:
            tables = {
                name
                for (name,) in connection.execute(
                    "SELECT name FROM sqlite_schema WHERE type = 'table'"
                )
            }
            assert {"users", "courses", "topics", "assessment_results", "study_sessions"} <= tables
        return AccountEntry.FIRST_RUN_SETUP

    accounts.entry_route.side_effect = entry
    lifecycle = DesktopLifecycle(factory)
    assert lifecycle.start() is DesktopPhase.FIRST_RUN_SETUP
    assert lifecycle.workspace is None and lifecycle.open_workspace() is None
    accounts.workspace_services.assert_not_called()

    with sqlite_transaction(path) as connection:
        owner_id = connection.execute(
            """INSERT INTO users (username, password_hash, display_name, is_active)
               VALUES (?, ?, ?, ?)""",
            ("fictional-student", "fixture-marker", "Fictional Student", 1),
        ).lastrowid
        course = CourseRepository(connection).create(
            owner_id, CourseDraft(code="EXAMPLE", name="Fictional course")
        )

    another_start = DesktopLifecycle(factory)
    assert another_start.start() is DesktopPhase.FIRST_RUN_SETUP
    assert observed_files == [False, True]
    with sqlite_transaction(path) as connection:
        assert CourseRepository(connection).get(course.course_id) == course
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    accounts.entry_route.side_effect = None
    assert lifecycle.refresh_entry() is DesktopPhase.SIGN_IN_REQUIRED
    assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
    assert lifecycle.accounts is accounts
    accounts.workspace_services.assert_not_called()


def test_startup_failures_stop_before_entry_and_workspace(tmp_path, accounts):
    database = tmp_path / "studyforge.db"
    rejected = Mock(side_effect=PersistenceError("Account startup is unavailable."))
    lifecycle = DesktopLifecycle(rejected, database=database)
    assert lifecycle.start() is DesktopPhase.STARTUP_FAILED
    assert lifecycle.error == "Account startup is unavailable."
    assert not database.exists()

    database.mkdir()
    supplied = Mock(return_value=accounts)
    lifecycle = DesktopLifecycle(supplied, database=database)
    assert lifecycle.start() is DesktopPhase.STARTUP_FAILED
    assert lifecycle.error == "The StudyForge database could not be initialized."
    assert lifecycle.accounts is lifecycle.open_workspace() is None
    accounts.entry_route.assert_not_called()
    accounts.workspace_services.assert_not_called()


def test_missing_workspace_dependencies_do_not_create_viewmodels(accounts, services, tmp_path):
    lifecycle = DesktopLifecycle(lambda _: accounts, database=tmp_path / "studyforge.db")
    assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
    accounts.workspace_services.return_value = None
    assert lifecycle.open_workspace() is None
    assert lifecycle.error == "The StudyForge workspace services are incomplete."

    def incomplete():
        return replace(services, dashboard=None)

    accounts.workspace_services.side_effect = incomplete
    assert lifecycle.open_workspace() is lifecycle.workspace is None
    assert lifecycle.error == "The StudyForge workspace services are incomplete."
    assert lifecycle.phase is DesktopPhase.SIGN_IN_REQUIRED


def test_workspace_uses_one_state_and_a_fresh_state_after_logout(accounts, services, tmp_path):
    accounts.current_permissions.return_value = frozenset({"preferences:read"})
    services.preferences.get_preferences.return_value = PreferencesView(75, "dark")
    lifecycle = DesktopLifecycle(lambda _: accounts, database=tmp_path / "studyforge.db")
    assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
    workspace = lifecycle.open_workspace()
    assert workspace is lifecycle.workspace and lifecycle.phase is DesktopPhase.WORKSPACE_AVAILABLE
    assert isinstance(workspace.courses, CoursesViewModel)
    assert isinstance(workspace.topics, TopicsViewModel)
    assert isinstance(workspace.assessments, AssessmentsViewModel)
    assert isinstance(workspace.planner, PlannerViewModel)
    assert isinstance(workspace.settings, SettingsViewModel)
    assert isinstance(workspace.undo, UndoViewModel)
    assert isinstance(workspace.dashboard, DashboardViewModel)

    services.dashboard.get_dashboard.return_value = dashboard_view(
        AcademicSnapshot(DAY, UTC, (), (), (), ()), PreferencesView(75, "dark")
    )
    services.courses.list_courses.return_value = []
    services.preferences.get_preferences.assert_called_once_with()
    assert workspace.settings.confirmed_preferences == PreferencesView(75, "dark")
    assert workspace.state.preferences == PreferencesView(75, "dark")
    assert workspace.planner.default_budget_minutes == 75
    assert workspace.dashboard.refresh() and workspace.courses.load_courses()
    workspace.state.notify_undo_applied(UndoReceipt(3, {UndoEntity.COURSE: (1,)}))
    assert services.dashboard.get_dashboard.call_count == 2
    assert services.courses.list_courses.call_count == 2

    def sign_out():
        assert lifecycle.workspace is None
        assert workspace.dashboard.dashboard is None

    accounts.sign_out.side_effect = sign_out
    assert lifecycle.sign_out() and lifecycle.phase is DesktopPhase.SIGNED_OUT
    workspace.state.notify_undo_applied(UndoReceipt(4, {UndoEntity.COURSE: (1,)}))
    workspace.state.update_preferences(PreferencesView(90))
    assert services.dashboard.get_dashboard.call_count == 2
    assert services.courses.list_courses.call_count == 2
    assert workspace.planner.default_budget_minutes == 75

    another_preferences = Mock(spec=PreferencesService)
    another_preferences.get_preferences.return_value = PreferencesView(45, "light")
    accounts.workspace_services.return_value = replace(services, preferences=another_preferences)
    another = lifecycle.open_workspace()
    assert another is not workspace and another.state is not workspace.state
    another_preferences.get_preferences.assert_called_once_with()
    assert another.state.preferences == PreferencesView(45, "light")
    assert another.dashboard.dashboard is None
    assert another.planner.default_budget_minutes == 45
    assert workspace.planner.default_budget_minutes == 75


def test_workspace_without_preferences_permission_skips_loading(accounts, services, tmp_path):
    accounts.current_permissions.return_value = frozenset({"audit:read"})
    lifecycle = DesktopLifecycle(lambda _: accounts, database=tmp_path / "studyforge.db")
    assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
    workspace = lifecycle.open_workspace()
    assert workspace is not None
    assert workspace.state.preferences is None and workspace.settings.load_error is None
    services.preferences.get_preferences.assert_not_called()


def test_preference_load_failure_leaves_workspace_available(accounts, services, tmp_path):
    accounts.current_permissions.return_value = frozenset({"preferences:read"})
    services.preferences.get_preferences.side_effect = PersistenceError("Settings unavailable.")
    lifecycle = DesktopLifecycle(lambda _: accounts, database=tmp_path / "studyforge.db")
    assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
    workspace = lifecycle.open_workspace()
    assert workspace is not None and lifecycle.phase is DesktopPhase.WORKSPACE_AVAILABLE
    assert workspace.settings.load_error == "Settings unavailable."
    assert workspace.planner.default_budget_minutes == PreferencesView().daily_budget_minutes
    assert workspace.state.preferences is None


def test_account_boundary_can_request_a_new_sign_in(accounts, tmp_path):
    lifecycle = DesktopLifecycle(lambda _: accounts, database=tmp_path / "studyforge.db")
    assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
    workspace = lifecycle.open_workspace()
    assert workspace is not None

    lifecycle.require_sign_in("Please sign in again.")
    assert lifecycle.phase is DesktopPhase.SIGN_IN_REQUIRED
    assert lifecycle.workspace is None and not workspace.dashboard.refresh()
    assert lifecycle.error == "Please sign in again."
    accounts.sign_out.assert_not_called()


def test_failed_sign_out_removes_workspace_and_exposes_an_error(accounts, tmp_path):
    lifecycle = DesktopLifecycle(lambda _: accounts, database=tmp_path / "studyforge.db")
    assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
    assert lifecycle.open_workspace() is not None
    accounts.sign_out.side_effect = PersistenceError("Could not close the account session.")

    assert not lifecycle.sign_out()
    assert lifecycle.workspace is lifecycle.accounts is None
    assert lifecycle.phase is DesktopPhase.STARTUP_FAILED
    assert lifecycle.error == "Could not close the account session."
    assert lifecycle.open_workspace() is None
