"""Exercise concrete production account and academic services against disposable SQLite."""

import asyncio
import base64
import json
import os
import secrets
import subprocess
import sys
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from struct import pack
from unittest.mock import Mock
from zlib import compress, crc32

import flet as ft
import pytest

from data.audit_repository import AuditRepository
from data.sqlite_connection import sqlite_transaction
from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from main import production_main
from security.accounts import build_accounts
from security.audit_checkpoint import CHECKPOINT_FILENAME, AuditCheckpoint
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
from services.account_port import AuditFailure, AuditVerificationStatus
from services.application_errors import (
    ConflictError,
    PersistenceError,
    StalePlanError,
    ValidationError,
)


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


def test_audit_checkpoint_rejects_an_unreadable_document(installation):
    checkpoint_path = installation.parent / "fixture-checkpoint.json"
    checkpoint_path.write_text("not a JSON document", encoding="utf-8")
    checkpoint = AuditCheckpoint(checkpoint_path, secrets.token_bytes(32), "fictional installation")
    with sqlite_transaction(installation) as connection:
        finding = checkpoint.find_failure(connection, required=True)
        assert finding.reason is AuditFailure.CHECKPOINT_INTEGRITY_FAILURE
        assert finding.missing_anchor_id is None
        with pytest.raises(PersistenceError, match="checkpoint"):
            checkpoint.verify(connection, required=True)


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        ("missing", AuditFailure.CHECKPOINT_MISSING_HISTORY),
        ("sealed_suffix", AuditFailure.CHECKPOINT_MISSING_HISTORY),
        ("mismatch", AuditFailure.CHECKPOINT_ENTRY_MISMATCH),
        ("mismatch_with_bad_entry", AuditFailure.ENTRY_INTEGRITY_MISMATCH),
    ],
)
def test_auditor_reports_checkpoint_failure_with_only_supported_details(
    installation, administrator, monkeypatch, failure, expected
):
    admin, confirmation = administrator
    _, password = add_account(admin.accounts, confirmation, "sample-auditor", {"Auditor"})
    auditor = sign_in(installation, "sample-auditor", password)
    with pytest.raises(AuthorizationDenied):
        admin.accounts.verify_audit_detailed()

    checkpoint = installation.parent / CHECKPOINT_FILENAME
    before = checkpoint.read_bytes()
    original_at = AuditRepository.at
    original_in_order = AuditRepository.in_order
    sealed_id = json.loads(before)["event_id"]

    def unavailable_anchor(repository, event_id):
        if failure in ("missing", "sealed_suffix"):
            return None
        entry = original_at(repository, event_id)
        return replace(entry, event_mac=bytes(32))

    def read_visible_entries(repository):
        for row in original_in_order(repository):
            if failure == "sealed_suffix" and row.event_id >= sealed_id:
                return
            if failure == "mismatch_with_bad_entry" and row.event_id == 1:
                yield replace(row, action="fictional mismatch")
            else:
                yield row

    monkeypatch.setattr(AuditRepository, "at", unavailable_anchor)
    monkeypatch.setattr(AuditRepository, "in_order", read_visible_entries)
    report = auditor.accounts.verify_audit_detailed()
    assert report.status is AuditVerificationStatus.INVALID
    assert report.reason is expected
    if failure == "sealed_suffix":
        assert report.first_invalid_entry_id == sealed_id
        assert report.verified_entries == sealed_id - 1
    elif failure == "mismatch_with_bad_entry":
        assert report.first_invalid_entry_id == 1
        assert report.verified_entries == 0
    else:
        assert report.first_invalid_entry_id is None
        assert report.verified_entries > 0
    assert checkpoint.read_bytes() == before
    with pytest.raises(PersistenceError, match="checkpoint"):
        auditor.accounts.verify_audit()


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


def _walk(control):
    if not isinstance(control, ft.Control):
        return
    yield control
    for name in ("controls", "rows", "cells", "actions"):
        for child in getattr(control, name, ()):
            yield from _walk(child)
    for name in ("content", "title", "subtitle"):
        yield from _walk(getattr(control, name, None))


def _texts(root):
    return {node.value for node in _walk(root) if isinstance(node, ft.Text) and node.visible}


def _find(root, kind, label):
    for control in _walk(root):
        if isinstance(control, kind):
            value = getattr(control, "label", getattr(control, "content", None))
            if value == label:
                return control
    raise AssertionError(f"Missing {label!r}")


def _click(root, label):
    action = _find(root, (ft.Button, ft.TextButton), label)
    assert action.visible and not action.disabled
    action.on_click(None)


def _account_menu(root, *, compact=False):
    key = "account-profile-compact" if compact else "account-profile"
    return next(node for node in _walk(root) if node.key == key)


def _account_action(root, label, *, compact=False):
    menu = _account_menu(root, compact=compact)
    return next(item for item in menu.items if item.content == label).on_click


def _field(root, label, value):
    _find(root, ft.TextField, label).value = value


def _select(root, label, value, *, notify=False):
    selector = _find(root, ft.Dropdown, label)
    selector.value = value
    if notify:
        selector.on_select(None)


def _card(root, label):
    return next(
        node
        for node in reversed(list(_walk(root)))
        if isinstance(node, ft.Container) and label in _texts(node)
    )


def _risk_rows(root):
    table = next(node for node in _walk(root) if isinstance(node, ft.DataTable))
    return [tuple(cell.content.value for cell in row.cells) for row in table.rows]


def _desktop(installation, monkeypatch):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(installation.parent))
    monkeypatch.setattr(ft.Column, "update", lambda self: None)
    page = Mock(spec=ft.Page)
    page.window = ft.Window()
    page.width = 1280
    dialogs = []
    page.show_dialog.side_effect = dialogs.append
    page.pop_dialog.side_effect = lambda: dialogs.pop() if dialogs else None
    production_main(page)
    return page, page.add.call_args.args[1], dialogs


def _sign_in_view(root, username, password):
    assert "Sign in" in _texts(root)
    _field(root, "Username", username)
    _field(root, "Password", password)
    _click(root, "Sign in")


def _create_account_view(root, dialogs, username, password, admin_password, role):
    _click(root, "Create account")
    _field(dialogs[-1], "Username", username)
    _field(dialogs[-1], "Confidential display name", f"Fictional {username}")
    _field(dialogs[-1], "New account password", password)
    _field(dialogs[-1], "Your administrator password", admin_password)
    _click(dialogs[-1], "Create")
    assert not dialogs
    _click(_card(root, username), "Roles")
    _find(dialogs[-1], ft.Checkbox, role).value = True
    _field(dialogs[-1], "Your administrator password", admin_password)
    _click(dialogs[-1], "Save roles")
    assert not dialogs


def test_production_desktop_dashboard_refreshes_risk_table_in_place(
    installation, administrator, monkeypatch
):
    admin, admin_password = administrator
    _, password = add_account(admin.accounts, admin_password, "risk-student", {"Student"})
    student = sign_in(installation, "risk-student", password)
    services = student.accounts.workspace_services()
    page, root, _ = _desktop(installation, monkeypatch)
    _sign_in_view(root, "risk-student", password)

    table_labels = ("On Track", "Moderate Risk", "High Risk", "Unassessed")
    assert _risk_rows(root) == [(label, "0", "—") for label in table_labels]
    course = services.courses.create_course(
        CourseDraft(code="QA-RISK", name="Fictional risk course")
    ).record
    topics = [
        services.topics.create_topic(course.course_id, TopicDraft(title=title)).record
        for title in ("First topic", "Second topic", "Third topic")
    ]
    for topic, score in zip(topics[:2], (95, 70), strict=True):
        services.assessments.record_assessment_result(
            topic.topic_id,
            AssessmentResultDraft(
                assessment_name="Fictional assessment",
                attempted_on=date.today(),
                score_percent=score,
            ),
        )

    _click(root, "Refresh")
    assert _risk_rows(root) == [
        ("On Track", "1", "33.3%"),
        ("Moderate Risk", "1", "33.3%"),
        ("High Risk", "0", "0.0%"),
        ("Unassessed", "1", "33.3%"),
    ]
    next(
        node
        for node in _walk(root)
        if isinstance(node, ft.Chip) and node.label.value == "Unassessed"
    ).on_select(None)
    assert any(text.endswith(". Third topic") for text in _texts(root) if text)

    services.assessments.record_assessment_result(
        topics[2].topic_id,
        AssessmentResultDraft(
            assessment_name="Fictional assessment", attempted_on=date.today(), score_percent=0
        ),
    )
    page.width = 360
    page.on_resize(None)
    _click(root, "Refresh")
    assert _risk_rows(root) == [
        ("On Track", "1", "33.3%"),
        ("Moderate Risk", "1", "33.3%"),
        ("High Risk", "1", "33.3%"),
        ("Unassessed", "0", "0.0%"),
    ]
    assert "No recommendations match this filter." in _texts(root)
    assert student.sign_out()
    page.on_disconnect(None)


def test_production_desktop_student_workflow_and_restart(installation, monkeypatch):
    page, root, dialogs = _desktop(installation, monkeypatch)
    password = secrets.token_urlsafe(32)
    student_password = secrets.token_urlsafe(32)
    _field(root, "Username", "test-admin")
    _field(root, "Display name", "Fictional administrator")
    _field(root, "Password", password)
    _field(root, "Confirm password", password)
    _click(root, "Create administrator")
    _sign_in_view(root, "test-admin", password)
    _click(root, "Accounts")
    _create_account_view(root, dialogs, "sample-student", student_password, password, "Student")
    _account_action(root, "Sign out")(None)
    _sign_in_view(root, "sample-student", student_password)
    with pytest.raises(AssertionError, match="Missing"):
        _find(root, ft.TextButton, "Accounts")

    sidebar = next(node for node in _walk(root) if node.key == "workspace-sidebar")
    assert sidebar.visible
    sidebar_toggle = next(node for node in _walk(root) if node.key == "sidebar-toggle")
    expanded_width = sidebar.width
    sidebar_toggle.on_click(None)
    assert sidebar.width < expanded_width
    about_link = next(node for node in _walk(root) if node.key == "sidebar-about")
    assert isinstance(about_link, ft.IconButton) and about_link.tooltip == "About"
    about_link.on_click(None)
    assert "Project team" in _texts(root)
    assert sidebar_toggle.tooltip == "Expand navigation"
    sidebar_toggle.on_click(None)
    assert sidebar.width == expanded_width
    profile = _account_menu(root)
    assert "sample-student" in _texts(profile)
    assert "Sign out" not in _texts(root)
    assert [item.content for item in profile.items] == [
        "Settings",
        "About",
        "Choose profile picture",
        "Sign out",
    ]
    appearance_menu = next(node for node in _walk(root) if node.key == "appearance")
    assert appearance_menu.visible
    assert [item.content for item in appearance_menu.items if item.checked] == [
        "Use system appearance"
    ]
    next(item for item in appearance_menu.items if item.content == "Light mode").on_click(None)
    assert page.theme_mode is ft.ThemeMode.LIGHT
    profile.items[0].on_click(None)
    assert "Settings" in _texts(root)
    page.width = 360
    page.on_resize(None)
    assert not sidebar.visible and _find(root, ft.Dropdown, "Navigate").visible
    compact_profile = _account_menu(root, compact=True)
    assert [item.content for item in compact_profile.items] == [
        "Settings",
        "About",
        "Choose profile picture",
        "Sign out",
    ]
    _select(root, "Navigate", "courses", notify=True)
    _field(root, "Course code", "GUI-101")
    _field(root, "Course name", "Fictional study course")
    page.width = 1280
    page.on_resize(None)
    assert (
        sidebar.visible
        and _find(root, ft.TextField, "Course name").value == "Fictional study course"
    )
    sidebar_toggle.on_click(None)
    assert _find(root, ft.TextField, "Course name").value == "Fictional study course"
    sidebar_toggle.on_click(None)
    page.width = 360
    page.on_resize(None)
    _click(root, "Add course")
    assert "Saved GUI-101." in _texts(root)
    _click(_card(root, "GUI-101"), "Topics")
    _click(root, "Add topic")
    _field(dialogs[-1], "Topic title", "Fictional practice")
    _select(dialogs[-1], "Difficulty", "4")
    _click(dialogs[-1], "Save")
    _select(root, "Navigate", "dashboard", notify=True)
    assert ("Unassessed", "1", "100.0%") in _risk_rows(root)
    _select(root, "Navigate", "topics", notify=True)
    _click(_card(root, "Fictional practice"), "Assessments")
    _click(root, "Record assessment")
    _field(dialogs[-1], "Assessment name", "Fictional quiz")
    _field(dialogs[-1], "Score (%)", "0")
    _click(dialogs[-1], "Save")
    assert "0.0% · Attempt 1" in _texts(root)
    _select(root, "Navigate", "dashboard", notify=True)
    assert "0.0%" in _texts(root)
    assert _risk_rows(root) == [
        ("On Track", "0", "0.0%"),
        ("Moderate Risk", "0", "0.0%"),
        ("High Risk", "1", "100.0%"),
        ("Unassessed", "0", "0.0%"),
    ]
    filters = {node.label.value: node for node in _walk(root) if isinstance(node, ft.Chip)}
    filters["Unassessed"].on_select(None)
    assert "No recommendations match this filter." in _texts(root)
    filters = {node.label.value: node for node in _walk(root) if isinstance(node, ft.Chip)}
    filters["High Risk"].on_select(None)
    assert "1. Fictional practice" in _texts(root)
    _select(root, "Navigate", "planner", notify=True)
    budget = _find(root, ft.TextField, "Minute budget override (optional)")
    budget.value = "30"
    _click(root, "Generate preview")
    assert "30 min allocated · 0 min unallocated" in _texts(root)
    save_plan = _find(root, ft.Button, "Save plan")
    assert not save_plan.disabled
    page.width = 1280
    page.on_resize(None)
    assert _find(root, ft.TextField, "Minute budget override (optional)") is budget
    assert budget.value == "30" and not save_plan.disabled
    budget.value = "-1"
    budget.on_change(None)
    assert save_plan.disabled and "30 min allocated · 0 min unallocated" not in _texts(root)
    _click(root, "Generate preview")
    assert "Enter a whole-minute budget from 0 to 1440." in _texts(root)
    assert save_plan.disabled
    page.width = 360
    page.on_resize(None)
    budget.value = "30"
    budget.on_change(None)
    _click(root, "Generate preview")
    _click(root, "Save plan")
    _select(root, "Navigate", "sessions", notify=True)
    _click(root, "Start")
    _click(dialogs[-1], "Start")
    _click(root, "Complete")
    _field(dialogs[-1], "Actual study minutes", "24")
    _click(dialogs[-1], "Complete")
    assert "30 min planned · 24 min actual" in _texts(root)
    _select(root, "Navigate", "dashboard", notify=True)
    assert "24 min" in _texts(root)
    _select(root, "Navigate", "settings", notify=True)
    _field(root, "Daily study budget (minutes)", "75")
    _select(root, "Appearance", "dark")
    _click(root, "Save preferences")
    assert page.theme_mode is ft.ThemeMode.DARK
    _field(root, "Daily study budget (minutes)", "99")
    compact_appearance = next(node for node in _walk(root) if node.key == "appearance-compact")
    next(
        item for item in compact_appearance.items if item.content == "Use system appearance"
    ).on_click(None)
    assert page.theme_mode is ft.ThemeMode.SYSTEM
    assert _find(root, ft.TextField, "Daily study budget (minutes)").value == "99"
    assert _find(root, ft.Dropdown, "Appearance").value == "system"
    next(item for item in compact_appearance.items if item.content == "Dark mode").on_click(None)
    assert page.theme_mode is ft.ThemeMode.DARK
    assert [item.content for item in compact_appearance.items if item.checked] == ["Dark mode"]
    _select(root, "Navigate", "assessments", notify=True)
    _click(_card(root, "Fictional quiz"), "Delete")
    _click(dialogs[-1], "Delete")
    assert "Fictional quiz" not in _texts(root)
    _account_action(root, "Sign out", compact=True)(None)
    assert "Sign in" in _texts(root)

    page, root, dialogs = _desktop(installation, monkeypatch)
    _sign_in_view(root, "sample-student", student_password)
    assert page.theme_mode is ft.ThemeMode.DARK
    _click(root, "Study planner")
    assert "Saved daily budget: 75 min" in _texts(root)
    _click(root, "Undo")
    _click(_card(root, "Restore deleted record · Fictional quiz"), "Review undo")
    _click(dialogs[-1], "Restore")
    _click(root, "Assessments")
    assert "Fictional quiz" in _texts(root)
    _click(_card(root, "Fictional quiz"), "Retake")
    retake_form = dialogs[-1]
    assert _find(retake_form, ft.TextField, "Assessment name").disabled
    assert _find(retake_form, ft.TextField, "Score (%)").value == ""
    _field(retake_form, "Score (%)", "80")
    _click(retake_form, "Save")
    assert {"0.0% · Attempt 1", "80.0% · Attempt 2"} <= _texts(root)
    _account_action(root, "Sign out")(None)
    assert "Sign in" in _texts(root)
    assert not any(isinstance(node, ft.DataTable) for node in _walk(root))


def test_production_desktop_profile_picture_roundtrip(installation, administrator, monkeypatch):
    def png_pixel(rgb: bytes) -> bytes:
        def chunk(kind: bytes, data: bytes) -> bytes:
            return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))

        return b"\x89PNG\r\n\x1a\n" + b"".join(
            [
                chunk(b"IHDR", pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)),
                chunk(b"IDAT", compress(b"\x00" + rgb)),
                chunk(b"IEND", b""),
            ]
        )

    def avatar(root, *, compact=False):
        return next(
            node
            for node in _walk(_account_menu(root, compact=compact))
            if isinstance(node, ft.CircleAvatar)
        )

    admin, password = administrator
    student_id, student_password = add_account(
        admin.accounts, password, "picture-student", {"Student"}
    )
    # Simulate an existing installation created before the profile picture table.
    with sqlite_transaction(installation) as connection:
        connection.execute("DROP TABLE account_profile_pictures")
    page, root, dialogs = _desktop(installation, monkeypatch)
    _sign_in_view(root, "picture-student", student_password)
    _click(root, "Settings")
    assert isinstance(avatar(root).content, ft.Text)
    preview = next(node for node in _walk(root) if node.key == "settings-profile-avatar")
    remove = _find(root, ft.TextButton, "Remove profile picture")
    assert isinstance(preview.content, ft.Text) and remove.disabled
    _field(root, "Daily study budget (minutes)", "37")
    selected_file = installation.parent / "fictional-picture.png"

    async def pick_files(self, **_):
        return [
            ft.FilePickerFile(
                id=1,
                name=selected_file.name,
                size=selected_file.stat().st_size,
                path=str(selected_file),
            )
        ]

    monkeypatch.setattr(ft.FilePicker, "pick_files", pick_files)
    original = png_pixel(b"\x20\x80\xa0")
    selected_file.write_bytes(original)
    asyncio.run(_find(root, ft.Button, "Add profile picture").on_click(None))
    assert preview.content.src == original and not remove.disabled
    assert avatar(root).content.src == original
    assert avatar(root, compact=True).content.src == original
    assert _find(root, ft.TextField, "Daily study budget (minutes)").value == "37"

    selected_file.write_bytes(b"not a picture")
    asyncio.run(_account_action(root, "Choose profile picture")(None))
    assert "Choose a valid still PNG or JPEG image." in _texts(root)
    assert avatar(root).content.src == original

    replacement = png_pixel(b"\x70\x40\x80")
    selected_file.write_bytes(replacement)
    asyncio.run(_find(root, ft.Button, "Change profile picture").on_click(None))
    assert preview.content.src == replacement
    assert avatar(root).content.src == replacement
    with sqlite_transaction(installation) as connection:
        stored = connection.execute(
            "SELECT protected_picture FROM account_profile_pictures WHERE user_id = ?",
            (student_id,),
        ).fetchone()[0]
        assert replacement not in stored
    assert admin.accounts.profile_picture() is None
    page.on_disconnect(None)

    page, root, dialogs = _desktop(installation, monkeypatch)
    _sign_in_view(root, "picture-student", student_password)
    assert avatar(root).content.src == replacement
    _click(root, "Settings")
    preview = next(node for node in _walk(root) if node.key == "settings-profile-avatar")
    assert preview.content.src == replacement
    _click(root, "Remove profile picture")
    _click(dialogs[-1], "Remove picture")
    assert isinstance(preview.content, ft.Text) and isinstance(avatar(root).content, ft.Text)
    assert _find(root, ft.TextButton, "Remove profile picture").disabled
    assert "Remove profile picture" not in {item.content for item in _account_menu(root).items}
    page.on_disconnect(None)
    reopened = sign_in(installation, "picture-student", student_password)
    assert reopened.accounts.profile_picture() is None


def test_production_desktop_adviser_and_auditor_routes(installation, administrator, monkeypatch):
    admin, password = administrator
    learner_id, learner_password = add_account(
        admin.accounts, password, "sample-learner", {"Student"}
    )
    adviser_id, adviser_password = add_account(
        admin.accounts, password, "sample-adviser", {"Academic Adviser"}
    )
    _, auditor_password = add_account(admin.accounts, password, "sample-auditor", {"Auditor"})
    admin.accounts.assign_adviser(adviser_id, learner_id, confirmation=password)
    learner = sign_in(installation, "sample-learner", learner_password)
    services = learner.workspace.services
    course = services.courses.create_course(CourseDraft(code="DEMO", name="Sample course")).record
    services.topics.create_topic(course.course_id, TopicDraft(title="Sample topic"))
    preview = services.planner.preview_plan(date.today(), 30)
    services.planner.save_plan(preview)
    submission_id = services.planner.submit_plan(preview.preview_ref)
    learner.sign_out()
    _, root, dialogs = _desktop(installation, monkeypatch)
    _sign_in_view(root, "sample-adviser", adviser_password)
    assert "Learning progress" in _texts(root)
    assert any(text.startswith(f"Plan #{submission_id}") for text in _texts(root))
    _click(root, "Accept plan")
    _click(dialogs[-1], "Accept plan")
    assert "Accepted" in _texts(root)
    _account_action(root, "Sign out")(None)
    _sign_in_view(root, "sample-auditor", auditor_password)
    _click(root, "Verify integrity")
    assert "Audit integrity verified." in _texts(root)
    read_entries = AuditRepository.in_order

    def first_entry_mismatch(repository):
        for row in read_entries(repository):
            yield replace(row, action="fictional mismatch") if row.event_id == 1 else row

    with monkeypatch.context() as patch:
        patch.setattr(AuditRepository, "in_order", first_entry_mismatch)
        _click(root, "Verify integrity")
        assert "Entry integrity mismatch at entry #1." in _texts(root)
    for label in ("Accounts", "Courses", "Academic advising"):
        with pytest.raises(AssertionError, match="Missing"):
            _find(root, ft.TextButton, label)
    _account_action(root, "Sign out")(None)


def test_production_desktop_admin_confidential_profile_and_account_state(
    installation, administrator, monkeypatch
):
    admin, password = administrator
    _, student_password = add_account(admin.accounts, password, "sample-profile", {"Student"})
    _, root, dialogs = _desktop(installation, monkeypatch)
    _sign_in_view(root, "example-admin", password)
    _click(root, "Accounts")

    profile_name = "Fictional updated profile"
    row = _card(root, "sample-profile")
    _click(row, "Edit profile")
    _field(dialogs[-1], "New confidential display name", profile_name)
    _field(dialogs[-1], "Your administrator password", password)
    _click(dialogs[-1], "Save")
    assert profile_name not in _texts(root)

    _click(_card(root, "sample-profile"), "Reveal name")
    dialog = dialogs[-1]
    assert profile_name not in _texts(dialog)
    _field(dialog, "Your administrator password", password)
    _click(dialog, "Reveal")
    assert profile_name in _texts(dialog)
    assert not _find(dialog, ft.TextField, "Your administrator password").value
    _click(dialog, "Close")
    assert profile_name not in _texts(dialog) and not dialogs

    _click(_card(root, "sample-profile"), "Deactivate")
    _field(dialogs[-1], "Your administrator password", password)
    _click(dialogs[-1], "Deactivate")
    _account_action(root, "Sign out")(None)
    _sign_in_view(root, "sample-profile", student_password)
    assert "Sign in" in _texts(root) and "Dashboard" not in _texts(root)

    _sign_in_view(root, "example-admin", password)
    _click(root, "Accounts")
    _click(_card(root, "sample-profile"), "Activate")
    _field(dialogs[-1], "Your administrator password", password)
    _click(dialogs[-1], "Activate")
    new_password = secrets.token_urlsafe(32)
    _click(_card(root, "sample-profile"), "Reset password")
    _field(dialogs[-1], "New account password", new_password)
    _field(dialogs[-1], "Your administrator password", password)
    _click(dialogs[-1], "Reset password")
    _account_action(root, "Sign out")(None)
    _sign_in_view(root, "sample-profile", new_password)
    assert "Dashboard" in _texts(root)
    _account_action(root, "Sign out")(None)
