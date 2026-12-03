"""Exercise concrete production account and academic services against disposable SQLite."""

import base64
import os
import secrets
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock

import flet as ft
import pytest

from data.sqlite_connection import sqlite_transaction
from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from main import production_main
from security.accounts import build_accounts
from security.authentication import SessionUnavailableError, SignInError
from security.authorization import AuthorizationDenied
from security.keys import AUDIT_KEY_ENV, FIELD_KEY_ENV, KEY_FILENAME
from services.academic_contracts import (
    AssessmentResultDraft,
    CourseDraft,
    PreferencesInput,
    PreferencesView,
    SessionDraft,
    SessionStatus,
    TopicDraft,
)
from services.application_errors import ConflictError, StalePlanError, ValidationError


@pytest.fixture
def installation(tmp_path, monkeypatch):
    monkeypatch.delenv(AUDIT_KEY_ENV, raising=False)
    monkeypatch.delenv(FIELD_KEY_ENV, raising=False)
    return tmp_path / "studyforge.db"


def start(database):
    lifecycle = DesktopLifecycle(build_accounts, database=database)
    lifecycle.start()
    return lifecycle


@pytest.fixture
def administrator(installation):
    lifecycle = start(installation)
    assert lifecycle.phase is DesktopPhase.FIRST_RUN_SETUP
    password = secrets.token_urlsafe(32)
    lifecycle.accounts.create_first_administrator(
        username="example-admin", display_name="Example administrator", password=password
    )
    assert lifecycle.refresh_entry() is DesktopPhase.SIGN_IN_REQUIRED
    lifecycle.accounts.sign_in(username="example-admin", password=password)
    assert lifecycle.open_workspace() is not None
    return lifecycle, password


def add_account(accounts, admin_password, name, roles):
    password = secrets.token_urlsafe(32)
    user_id = accounts.create_account(
        username=name, display_name=name, password=password, confirmation=admin_password
    )
    accounts.assign_roles(user_id, roles, confirmation=admin_password)
    return user_id, password


def sign_in(database, name, password):
    lifecycle = start(database)
    assert lifecycle.phase is DesktopPhase.SIGN_IN_REQUIRED
    lifecycle.accounts.sign_in(username=name, password=password)
    assert lifecycle.open_workspace() is not None
    return lifecycle


def test_first_run_roles_keys_and_repeated_provisioning(installation, administrator):
    lifecycle, password = administrator
    with sqlite_transaction(installation) as connection:
        assert connection.execute("SELECT COUNT(*) FROM roles").fetchone() == (4,)
        assert connection.execute("SELECT COUNT(*) FROM permissions").fetchone() == (18,)
        assert connection.execute("SELECT COUNT(*) FROM role_permissions").fetchone() == (31,)
        assert connection.execute("SELECT COUNT(*) FROM user_roles").fetchone() == (1,)
        encrypted = connection.execute("SELECT display_name FROM users").fetchone()[0]
        assert encrypted.startswith("fernet:") and "Example administrator" not in encrypted
    assert (installation.parent / KEY_FILENAME).is_file()
    assert lifecycle.sign_out()
    restarted = sign_in(installation, "example-admin", password)
    with pytest.raises(ConflictError, match="already complete"):
        restarted.accounts.create_first_administrator(
            username="example-other", display_name="Second administrator", password=password
        )
    with sqlite_transaction(installation) as connection:
        assert connection.execute("SELECT COUNT(*) FROM user_roles").fetchone() == (1,)


def test_existing_installation_refuses_missing_and_wrong_keys(
    installation, administrator, monkeypatch
):
    before = installation.read_bytes()
    original_key_file = installation.parent / KEY_FILENAME
    same = original_key_file.read_bytes()
    original_key_file.unlink()
    assert start(installation).phase is DesktopPhase.STARTUP_FAILED
    assert not original_key_file.exists()
    assert installation.read_bytes() == before

    monkeypatch.setenv(AUDIT_KEY_ENV, base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
    assert start(installation).phase is DesktopPhase.STARTUP_FAILED
    monkeypatch.setenv(FIELD_KEY_ENV, base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
    assert start(installation).phase is DesktopPhase.STARTUP_FAILED
    assert installation.read_bytes() == before
    original_key_file.write_bytes(same)
    if os.name == "posix":
        original_key_file.chmod(0o600)
    monkeypatch.delenv(AUDIT_KEY_ENV)
    monkeypatch.delenv(FIELD_KEY_ENV)
    assert start(installation).phase is DesktopPhase.SIGN_IN_REQUIRED


def test_sealed_audit_checkpoint_detects_tail_deletion(installation, administrator):
    lifecycle, _ = administrator
    assert lifecycle.sign_out()
    with sqlite_transaction(installation) as connection:
        connection.execute(
            "DELETE FROM security_audit WHERE event_id = (SELECT MAX(event_id) FROM security_audit)"
        )
    restarted = start(installation)
    assert restarted.phase is DesktopPhase.STARTUP_FAILED
    assert "audit checkpoint" in restarted.error


def test_course_survives_process_restart_with_actual_accounts_and_services(
    installation, administrator
):
    lifecycle, password = administrator
    saved = lifecycle.workspace.courses.create_course("EXAMPLE-101", "Fictional course")
    assert saved is not None
    course_id = saved.record.course_id
    assert lifecycle.sign_out()

    script = """
import sys
from pathlib import Path
from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from security.accounts import build_accounts

lifecycle = DesktopLifecycle(build_accounts, database=Path(sys.argv[1]))
assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
lifecycle.accounts.sign_in(username="example-admin", password=sys.stdin.read().strip())
workspace = lifecycle.open_workspace()
assert workspace is not None
for term in ("example-101", "fictional course"):
    assert workspace.courses.load_courses(term)
    assert len(workspace.courses.courses) == 1
    assert workspace.courses.courses[0].course_id == int(sys.argv[2])
assert lifecycle.sign_out()
"""
    source = Path(__file__).resolve().parents[1] / "src"
    subprocess.run(
        [sys.executable, "-B", "-c", script, str(installation), str(course_id)],
        input=password,
        env={**os.environ, "PYTHONPATH": str(source)},
        text=True,
        check=True,
        capture_output=True,
        timeout=20,
    )


def test_roles_ownership_adviser_scope_and_revocation(installation, administrator):
    admin, admin_password = administrator
    own = admin.accounts.workspace_services()
    admin_course = own.courses.create_course(CourseDraft(code="ADMIN", name="Own course")).record
    student_id, student_password = add_account(
        admin.accounts, admin_password, "example-student", {"Student"}
    )
    adviser_id, adviser_password = add_account(
        admin.accounts, admin_password, "example-adviser", {"Student", "Academic Adviser"}
    )
    auditor_id, auditor_password = add_account(
        admin.accounts, admin_password, "example-auditor", {"Auditor"}
    )
    with pytest.raises(ValidationError):
        admin.accounts.assign_roles(auditor_id, {"Student", "Auditor"}, confirmation=admin_password)

    student = sign_in(installation, "example-student", student_password)
    stud = student.accounts.workspace_services()
    with pytest.raises(AuthorizationDenied):
        stud.courses.get_course(admin_course.course_id)
    course = stud.courses.create_course(CourseDraft(code="LEARN", name="Learner course")).record
    assert [row.course_id for row in stud.courses.list_courses()] == [course.course_id]
    with pytest.raises(AuthorizationDenied):
        own.courses.get_course(course.course_id)
    with pytest.raises(AuthorizationDenied):
        student.accounts.assign_roles(student_id, {"Administrator"}, confirmation=student_password)
    topic = stud.topics.create_topic(course.course_id, TopicDraft(title="Planning")).record

    adviser = sign_in(installation, "example-adviser", adviser_password)
    advice = adviser.accounts.workspace_services()
    with pytest.raises(AuthorizationDenied):
        advice.dashboard.advising_summary(student_id)
    admin.accounts.assign_adviser(adviser_id, student_id, confirmation=admin_password)
    assert advice.dashboard.advising_summary(student_id).topic_count == 1
    with pytest.raises(AuthorizationDenied):
        advice.assessments.record_assessment_result(
            topic.topic_id,
            AssessmentResultDraft(
                assessment_name="Example score", attempted_on=date.today(), score_percent=100
            ),
        )
    preview = stud.planner.preview_plan(date.today(), 25)
    stud.planner.save_plan(preview)
    submission = stud.planner.submit_plan(preview.preview_ref)
    advice.planner.review_plan(submission, "accepted")
    with pytest.raises(ConflictError, match="already been reviewed"):
        advice.planner.review_plan(submission, "changes_requested")

    own_course = advice.courses.create_course(CourseDraft(code="ADVISE", name="Own course")).record
    advice.topics.create_topic(own_course.course_id, TopicDraft(title="Example topic"))
    own_preview = advice.planner.preview_plan(date.today(), 15)
    advice.planner.save_plan(own_preview)
    own_submission = advice.planner.submit_plan(own_preview.preview_ref)
    with pytest.raises(AuthorizationDenied):
        advice.planner.review_plan(own_submission, "accepted")

    auditor = sign_in(installation, "example-auditor", auditor_password)
    assert auditor.accounts.verify_audit() and auditor.accounts.audit_entries()
    with pytest.raises(AuthorizationDenied):
        auditor.accounts.workspace_services().courses.create_course(
            CourseDraft(code="AUDIT", name="Inaccessible")
        )
    with pytest.raises(AuthorizationDenied):
        admin.accounts.audit_entries()
    admin.accounts.assign_roles(student_id, set(), confirmation=admin_password)
    with pytest.raises(SessionUnavailableError):
        stud.courses.list_courses()
    admin.accounts.set_account_active(student_id, False, confirmation=admin_password)
    with pytest.raises(SessionUnavailableError):
        stud.courses.list_courses()
    with pytest.raises(SignInError):
        sign_in(installation, "example-student", student_password)


def test_real_services_share_data_and_persist_undo(installation, administrator):
    lifecycle, password = administrator
    services = lifecycle.accounts.workspace_services()
    course = services.courses.create_course(CourseDraft(code="DEMO", name="Course")).record
    topic = services.topics.create_topic(course.course_id, TopicDraft(title="Example topic")).record
    today = date.today()
    result = services.assessments.record_assessment_result(
        topic.topic_id,
        AssessmentResultDraft(
            assessment_name="Example score", attempted_on=today, score_percent=80
        ),
    ).record
    assert services.topics.get_topic(topic.topic_id).mastery_percent == 80
    assert services.dashboard.get_dashboard().summary.assessed_topic_count == 1
    with pytest.raises(ConflictError):
        services.courses.delete_course(course.course_id)
    assert (
        services.preferences.save_preferences(PreferencesInput(60, "dark")).daily_budget_minutes
        == 60
    )

    preview = services.planner.preview_plan(today + timedelta(days=1), 60)
    planned = services.planner.save_plan(preview)
    assert services.planner.save_plan(preview) == planned
    original = planned.sessions[0]
    moved = services.planner.reschedule_session(
        original.session_id, SessionDraft(scheduled_date=today, planned_minutes=30)
    )
    assert moved.undo_id is not None
    deleted = services.assessments.delete_assessment_result(result.result_id)
    assert services.dashboard.get_dashboard().summary.assessed_topic_count == 0
    assert lifecycle.sign_out()

    reopened = sign_in(installation, "example-admin", password)
    services = reopened.accounts.workspace_services()
    assert {row.undo_id for row in services.undo.list_available_undo()} == {
        moved.undo_id,
        deleted.undo_id,
    }
    assert services.undo.undo(deleted.undo_id).affected_ids["assessment_result"] == (
        result.result_id,
    )
    assert services.undo.undo(moved.undo_id).affected_ids["study_session"] == (original.session_id,)
    assert services.dashboard.get_dashboard().summary.assessed_topic_count == 1
    assert services.planner.get_session(original.session_id) == original
    assert services.planner.get_session(original.session_id).status is SessionStatus.PLANNED
    assert services.preferences.get_preferences() == PreferencesView(60, "dark")
    assert services.planner.save_plan(preview) == planned


def test_sensitive_admin_actions_require_password_and_permission_revocation_is_live(
    installation, administrator
):
    admin, password = administrator
    services = admin.accounts.workspace_services()
    with sqlite_transaction(installation) as connection:
        admin_id = connection.execute("SELECT id FROM users").fetchone()[0]
    with pytest.raises(SignInError):
        admin.accounts.create_account(
            username="other-account",
            display_name="Other account",
            password=secrets.token_urlsafe(32),
            confirmation=secrets.token_urlsafe(32),
        )
    with pytest.raises(AuthorizationDenied):
        admin.accounts.set_account_active(admin_id, False, confirmation=password)
    with pytest.raises(AuthorizationDenied):
        admin.accounts.assign_roles(admin_id, set(), confirmation=password)
    with sqlite_transaction(installation) as connection:
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone() == (1,)
        connection.execute(
            """
            DELETE FROM role_permissions
            WHERE role_id = (SELECT id FROM roles WHERE name = 'Administrator')
            AND permission_id = (SELECT id FROM permissions WHERE code = 'course:write')
            """
        )
    with pytest.raises(AuthorizationDenied):
        services.courses.create_course(CourseDraft(code="DENIED", name="Revoked permission"))
    restarted = sign_in(installation, "example-admin", password)
    with pytest.raises(AuthorizationDenied):
        restarted.accounts.workspace_services().courses.create_course(
            CourseDraft(code="DENIED", name="Revoked permission")
        )


def test_planner_rejects_stale_previews_and_undoes_terminal_status(installation, administrator):
    admin, _ = administrator
    services = admin.accounts.workspace_services()
    course = services.courses.create_course(CourseDraft(code="DEMO", name="Sample course")).record
    topic = services.topics.create_topic(course.course_id, TopicDraft(title="Topic")).record
    today = date.today()
    preview = services.planner.preview_plan(today, 60)
    planned = services.planner.create_session(
        topic.topic_id, SessionDraft(scheduled_date=today, planned_minutes=20)
    ).record
    with pytest.raises(StalePlanError):
        services.planner.save_plan(preview)
    started = services.planner.change_session_status(planned.session_id, SessionStatus.IN_PROGRESS)
    completed = services.planner.change_session_status(
        planned.session_id, SessionStatus.COMPLETED, actual_minutes=18
    )
    assert services.dashboard.get_dashboard().summary.completed_study_minutes == 18
    services.undo.undo(completed.undo_id)
    assert services.planner.get_session(planned.session_id) == started.record
    assert services.dashboard.get_dashboard().summary.completed_study_minutes == 0


def test_production_shell_routes_setup_signin_and_signout(installation, monkeypatch):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(installation.parent))
    monkeypatch.setattr(ft.Column, "update", lambda self: None)
    page = Mock(spec=ft.Page)
    production_main(page)
    shell = page.add.call_args.args[1]
    setup = shell.controls[0]
    assert setup.controls[0].value == "Create the first administrator"
    password = secrets.token_urlsafe(32)
    setup.controls[1].value = "test-admin"
    setup.controls[2].value = "Test administrator"
    setup.controls[3].value = password
    setup.controls[4].value = password
    setup.controls[5].on_click(None)
    signin = shell.controls[0]
    assert signin.controls[0].value == "Sign in"
    signin.controls[1].value = "test-admin"
    signin.controls[3].value = password
    signin.controls[5].on_click(None)
    assert shell.controls[1].controls[0].value == "Courses"
    courses = shell.controls[1].controls[2]
    editor = courses.controls[1].content.controls
    editor[1].value = "GUI-101"
    editor[2].value = "Fictional desktop smoke test"
    editor[4].on_click(None)
    assert editor[5].value == "Saved GUI-101."
    shell.controls[0].on_click(None)
    assert shell.controls[0].controls[0].value == "Sign in"
