"""Verify hardening and recovery with concrete StudyForge services and SQLite."""

import json
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

import recovery_cli
from data.sqlite_connection import sqlite_transaction
from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from security.accounts import build_accounts
from security.audit_checkpoint import CHECKPOINT_FILENAME
from security.authentication import SessionUnavailableError, SignInError
from security.authorization import AuthorizationDenied
from security.keys import AUDIT_KEY_ENV, FIELD_KEY_ENV, KEY_FILENAME, load_recovery_keys
from security.recovery import restore_archive
from services.academic_contracts import (
    AssessmentResultDraft,
    CourseDraft,
    MasteryState,
    PreferencesInput,
    PreferencesView,
    SessionDraft,
    SessionStatus,
    StudyActivity,
    TopicDraft,
)
from services.account_port import (
    AuditFailure,
    AuditVerification,
    AuditVerificationStatus,
    DesktopAccounts,
)
from services.application_errors import (
    ConflictError,
    NotFoundError,
    PersistenceError,
    StalePlanError,
)


@pytest.fixture
def installation(tmp_path, monkeypatch):
    monkeypatch.delenv(AUDIT_KEY_ENV, raising=False)
    monkeypatch.delenv(FIELD_KEY_ENV, raising=False)
    database = tmp_path / "studyforge.db"
    desktop = DesktopLifecycle(build_accounts, database=database)
    assert desktop.start() is DesktopPhase.FIRST_RUN_SETUP
    password = secrets.token_urlsafe(32)
    desktop.accounts.create_first_administrator(
        username="sample-admin", display_name="Sample Admin", password=password
    )
    assert desktop.refresh_entry() is DesktopPhase.SIGN_IN_REQUIRED
    desktop.accounts.sign_in(username="sample-admin", password=password)
    assert desktop.open_workspace() is not None
    return database, desktop, password


def add_account(installation, username, *roles):
    _, desktop, confirmation = installation
    password = secrets.token_urlsafe(32)
    user_id = desktop.accounts.create_account(
        username=username,
        display_name="Fictional account",
        password=password,
        confirmation=confirmation,
    )
    desktop.accounts.assign_roles(user_id, set(roles), confirmation=confirmation)
    return user_id, password


def sign_in(database, username, password):
    desktop = DesktopLifecycle(build_accounts, database=database)
    assert desktop.start() is DesktopPhase.SIGN_IN_REQUIRED, desktop.error
    desktop.accounts.sign_in(username=username, password=password)
    assert desktop.open_workspace() is not None, desktop.error
    return desktop


def test_concurrent_retakes_append_to_the_same_assessment_and_preserve_undo(installation):
    database, _, _ = installation
    _, password = add_account(installation, "sample-retakes", "Student")
    workspace = sign_in(database, "sample-retakes", password).accounts.workspace_services()
    peer = sign_in(database, "sample-retakes", password).accounts.workspace_services()
    course = workspace.courses.create_course(CourseDraft(code="RT", name="Retakes")).record
    topic = workspace.topics.create_topic(course.course_id, TopicDraft(title="Practice")).record
    day = date.today()
    first = workspace.assessments.record_assessment_result(
        topic.topic_id,
        AssessmentResultDraft(assessment_name="Quiz", attempted_on=day, score_percent=50),
    ).record
    archived = workspace.assessments.record_assessment_result(
        topic.topic_id,
        AssessmentResultDraft(
            assessment_name="QUIZ", attempted_on=day, score_percent=60, attempt_no=2
        ),
    ).record
    receipt = workspace.assessments.delete_assessment_result(archived.result_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(service.assessments.record_retake, first.result_id, day, grade)
            for service, grade in ((workspace, 70), (peer, 80))
        ]
        retakes = [job.result().record for job in jobs]

    assert {row.attempt_no for row in retakes} == {3, 4}
    assert len({first.result_id, archived.result_id, *(row.result_id for row in retakes)}) == 4
    workspace.undo.undo(receipt.undo_id)
    assert {
        row.attempt_no for row in workspace.assessments.list_assessment_results(topic.topic_id)
    } == {1, 2, 3, 4}


def test_learning_state_refreshes_after_completion_score_correction_delete_and_undo(installation):
    database, _, _ = installation
    _, password = add_account(installation, "sample-learning", "Student")
    workspace = sign_in(database, "sample-learning", password).workspace
    course = workspace.services.courses.create_course(
        CourseDraft(code="LEARN", name="Learning practice")
    ).record
    topic = workspace.services.topics.create_topic(
        course.course_id, TopicDraft(title="Recall")
    ).record
    day = date.today()
    assert workspace.dashboard.refresh()
    assert workspace.topics.load_topics(course.course_id)
    assert workspace.planner.load_rankings()

    def check(state, mastery):
        for row in (
            workspace.topics.topics[0],
            workspace.dashboard.dashboard.ranked_topics[0],
            workspace.planner.ranked_topics[0],
        ):
            assert (row.mastery_state, row.mastery_percent) == (state, mastery)

    check(MasteryState.NOT_STARTED, None)
    session = workspace.planner.create_session(topic.topic_id, day, 20)
    assert workspace.planner.change_session_status(
        session.record.session_id, SessionStatus.IN_PROGRESS
    )
    assert workspace.planner.change_session_status(
        session.record.session_id, SessionStatus.COMPLETED, actual_minutes=15
    )
    check(MasteryState.LEARNING, None)
    assert workspace.planner.ranked_topics[0].activity.kind is StudyActivity.RETRIEVAL_PRACTICE
    new = workspace.assessments.record_assessment_result(topic.topic_id, "Quiz", day, 0)
    check(MasteryState.WEAK, 0)
    assert workspace.assessments.update_assessment_result(new.record.result_id, "Quiz", day, 80, 1)
    check(MasteryState.MASTERED, 80)
    deleted = workspace.assessments.delete_assessment_result(new.record.result_id)
    check(MasteryState.LEARNING, None)
    assert workspace.undo.undo(deleted.undo_id)
    check(MasteryState.MASTERED, 80)


def test_admin_account_projection_encryption_and_revocation(installation):
    database, admin, confirmation = installation
    user_id, password = add_account(installation, "sample-student", "Student")
    _, auditor_password = add_account(installation, "sample-auditor", "Auditor")
    student = sign_in(database, "sample-student", password)
    auditor = sign_in(database, "sample-auditor", auditor_password)
    from_student = student.accounts.workspace_services()

    (masked,) = admin.accounts.list_accounts("STUDENT")
    assert masked.user_id == user_id and masked.display_name == "••••"
    assert masked.roles == ("Student",)
    assert admin.accounts.get_account(user_id) == masked
    assert (
        admin.accounts.reveal_account_name(user_id, confirmation=confirmation)
        == "Fictional account"
    )
    with pytest.raises(SignInError):
        admin.accounts.update_account(user_id, display_name="Sample change", confirmation="")
    with pytest.raises(AuthorizationDenied):
        auditor.accounts.list_accounts()
    with pytest.raises(AuthorizationDenied):
        auditor.accounts.update_account(
            user_id, display_name="Denied", confirmation=auditor_password
        )

    updated = admin.accounts.update_account(
        user_id, display_name="Fictional Display", confirmation=confirmation
    )
    assert updated == masked
    with sqlite_transaction(database) as connection:
        (stored,) = connection.execute(
            "SELECT display_name FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        assert stored.startswith("fernet:") and "Fictional Display" not in stored
    assert admin.sign_out()
    admin = sign_in(database, "sample-admin", confirmation)
    assert admin.accounts.get_account(user_id) == updated
    assert (
        admin.accounts.reveal_account_name(user_id, confirmation=confirmation)
        == "Fictional Display"
    )
    admin.accounts.assign_roles(user_id, set(), confirmation=confirmation)
    with pytest.raises(SessionUnavailableError):
        from_student.courses.list_courses()
    events = auditor.accounts.audit_entries()
    assert any(event.action == "account.update" and event.outcome == "success" for event in events)
    assert any(event.action == "account.update" and event.outcome == "denied" for event in events)
    assert "Fictional Display" not in repr(events)
    assert auditor.accounts.verify_audit()


def test_startup_migrates_legacy_display_names_preserving_identity(installation):
    database, admin, confirmation = installation
    user_id, _ = add_account(installation, "sample-legacy", "Student")
    assert admin.sign_out()
    with sqlite_transaction(database) as connection:
        connection.execute(
            "UPDATE users SET display_name = ? WHERE id = ?", ("Sample Legacy", user_id)
        )
    restarted = sign_in(database, "sample-admin", confirmation)
    assert (
        restarted.accounts.reveal_account_name(user_id, confirmation=confirmation)
        == "Sample Legacy"
    )
    with sqlite_transaction(database) as connection:
        (stored,) = connection.execute(
            "SELECT display_name FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        assert stored.startswith("fernet:")
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_sensitive_operations_fail_closed_on_invalid_storage(installation):
    database, admin, confirmation = installation
    user_id, _ = add_account(installation, "sample-student", "Student")
    with sqlite_transaction(database) as connection:
        connection.execute(
            "UPDATE users SET display_name = ? WHERE id = ?", ("fernet:invalid", user_id)
        )
    with pytest.raises(PersistenceError, match="could not be decrypted"):
        admin.accounts.reveal_account_name(user_id, confirmation=confirmation)
    assert admin.accounts.get_account(user_id).display_name == "••••"
    destination = database.parent / "rejected.zip"
    with pytest.raises(PersistenceError):
        admin.accounts.create_backup(destination, confirmation=confirmation)
    assert not destination.exists()

    checkpoint = database.parent / CHECKPOINT_FILENAME
    checkpoint.write_text("{}", encoding="utf-8")
    courses = admin.accounts.workspace_services().courses
    with pytest.raises(PersistenceError, match="checkpoint"):
        courses.create_course(CourseDraft(code="BLOCK", name="Unavailable"))
    assert courses.list_courses() == []


def test_permission_catalog_upgrade_preserves_grants_and_revocations(installation):
    database, admin, confirmation = installation
    assert admin.sign_out()
    with sqlite_transaction(database) as connection:
        connection.execute("DELETE FROM security_state WHERE name = 'permission_format'")
        connection.execute("UPDATE permissions SET code = replace(code, ':', '.')")
        (removed,) = connection.execute(
            "SELECT id FROM permissions WHERE code = 'course.write'"
        ).fetchone()
        connection.execute("DELETE FROM role_permissions WHERE permission_id = ?", (removed,))
    reopened = sign_in(database, "sample-admin", confirmation)
    assert "course:read" in reopened.accounts.current_permissions()
    assert "course:write" not in reopened.accounts.current_permissions()
    with pytest.raises(AuthorizationDenied):
        reopened.accounts.workspace_services().courses.create_course(
            CourseDraft(code="OLD", name="Denied")
        )
    with sqlite_transaction(database) as connection:
        assert connection.execute(
            "SELECT code FROM permissions WHERE id = ?", (removed,)
        ).fetchone() == ("course:write",)
        assert connection.execute("SELECT COUNT(*) FROM permissions").fetchone() == (18,)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_all_four_roles_against_all_eighteen_service_permissions(installation):
    database, admin, confirmation = installation
    student_id, student_password = add_account(installation, "sample-student", "Student")
    adviser_id, adviser_password = add_account(installation, "sample-adviser", "Academic Adviser")
    _, auditor_password = add_account(installation, "sample-auditor", "Auditor")
    student = sign_in(database, "sample-student", student_password)
    adviser = sign_in(database, "sample-adviser", adviser_password)
    auditor = sign_in(database, "sample-auditor", auditor_password)
    admin.accounts.assign_adviser(adviser_id, student_id, confirmation=confirmation)
    admin_services = admin.accounts.workspace_services()
    student_services = student.accounts.workspace_services()
    today = date.today()

    def academic_data(services):
        course = services.courses.create_course(CourseDraft(code="SCOPE", name="Sample")).record
        topic = services.topics.create_topic(
            course.course_id, TopicDraft(title="Sample topic")
        ).record
        return course.course_id, topic.topic_id

    admin_data = academic_data(admin_services)
    student_data = academic_data(student_services)
    preview = student_services.planner.preview_plan(today, 30)
    student_services.planner.save_plan(preview)
    submission = student_services.planner.submit_plan(preview.preview_ref)
    academics = {
        "course:read",
        "course:write",
        "topic:read",
        "topic:write",
        "assessment:read",
        "assessment:write",
        "session:read",
        "session:write",
        "preferences:read",
        "preferences:write",
        "dashboard:read",
        "undo:read",
        "undo:apply",
    }
    cases = (
        (admin, confirmation, admin_data, academics | {"account:manage", "role:assign"}),
        (student, student_password, student_data, academics),
        (adviser, adviser_password, student_data, {"advising:read", "study_plan:review"}),
        (auditor, auditor_password, student_data, {"audit:read"}),
    )
    for desktop, password, (course_id, topic_id), expected in cases:
        accounts = desktop.accounts
        services = accounts.workspace_services()
        assert accounts.current_permissions() == expected
        commands = {
            "course:read": services.courses.list_courses,
            "course:write": lambda: services.courses.create_course(
                CourseDraft(code="CHECK", name="Sample")
            ),
            "topic:read": lambda: services.topics.list_topics(course_id),
            "topic:write": lambda: services.topics.create_topic(
                course_id, TopicDraft(title="New topic")
            ),
            "assessment:read": lambda: services.assessments.list_assessment_results(topic_id),
            "assessment:write": lambda: services.assessments.record_assessment_result(
                topic_id,
                AssessmentResultDraft(assessment_name="Quiz", attempted_on=today, score_percent=75),
            ),
            "session:read": services.planner.list_sessions,
            "session:write": lambda: services.planner.create_session(
                topic_id,
                SessionDraft(scheduled_date=today + timedelta(days=1), planned_minutes=25),
            ),
            "preferences:read": services.preferences.get_preferences,
            "preferences:write": lambda: services.preferences.save_preferences(PreferencesInput()),
            "dashboard:read": services.dashboard.get_dashboard,
            "undo:read": services.undo.list_available_undo,
            "undo:apply": lambda: services.undo.undo(-1),
            "account:manage": accounts.list_accounts,
            "role:assign": lambda: accounts.assign_roles(
                student_id, {"Student"}, confirmation=password
            ),
            "advising:read": services.dashboard.list_assigned_learners,
            "study_plan:review": lambda: services.planner.review_plan(submission, "accepted"),
            "audit:read": accounts.audit_entries,
        }
        assert len(commands) == 18
        for permission, command in commands.items():
            if permission not in expected:
                with pytest.raises(AuthorizationDenied, match="action is unavailable"):
                    command()
            elif permission == "undo:apply":
                with pytest.raises(NotFoundError):
                    command()
            else:
                command()


def test_adviser_scope_submission_snapshot_and_live_revocation(installation):
    database, admin, confirmation = installation
    learner_id, password = add_account(installation, "sample-student", "Student")
    adviser_id, adviser_password = add_account(installation, "sample-adviser", "Academic Adviser")
    learner = sign_in(database, "sample-student", password).accounts.workspace_services()
    adviser = sign_in(database, "sample-adviser", adviser_password).accounts.workspace_services()
    course = learner.courses.create_course(CourseDraft(code="SCOPE", name="Sample course")).record
    topic = learner.topics.create_topic(course.course_id, TopicDraft(title="Sample topic")).record
    today = date.today()

    stale = learner.planner.preview_plan(today + timedelta(days=1), 35)
    (session,) = learner.planner.save_plan(stale).sessions
    learner.planner.reschedule_session(
        session.session_id,
        SessionDraft(scheduled_date=today + timedelta(days=2), planned_minutes=35),
    )
    with pytest.raises(ConflictError, match="changed before submission"):
        learner.planner.submit_plan(stale.preview_ref)

    preview = learner.planner.preview_plan(today, 35)
    (session,) = learner.planner.save_plan(preview).sessions
    submission_id = learner.planner.submit_plan(preview.preview_ref)
    assert learner.planner.submit_plan(preview.preview_ref) == submission_id
    assert adviser.dashboard.list_assigned_learners() == []
    with pytest.raises(AuthorizationDenied):
        adviser.planner.advising_submissions(learner_id)
    with pytest.raises(AuthorizationDenied):
        adviser.planner.review_plan(submission_id, "accepted")

    admin.accounts.assign_adviser(adviser_id, learner_id, confirmation=confirmation)
    (assigned,) = adviser.dashboard.list_assigned_learners()
    assert (assigned.learner_id, assigned.username) == (learner_id, "sample-student")
    assert adviser.dashboard.advising_summary(learner_id).topic_count == 1
    (pending,) = adviser.planner.advising_submissions(learner_id)
    assert pending.reviewer_id is None
    (allocation,) = pending.allocations
    assert (allocation.session_id, allocation.planned_minutes) == (session.session_id, 35)
    with pytest.raises(AuthorizationDenied):
        adviser.topics.update_topic(topic.topic_id, TopicDraft(title="Unavailable"))
    adviser.planner.review_plan(submission_id, "changes_requested")
    (reviewed,) = learner.planner.list_plan_submissions()
    assert (reviewed.reviewer_id, reviewed.decision) == (adviser_id, "changes_requested")
    assert reviewed.reviewed_at is not None and reviewed.allocations == pending.allocations
    admin.accounts.unassign_adviser(adviser_id, learner_id, confirmation=confirmation)
    assert adviser.dashboard.list_assigned_learners() == []
    with pytest.raises(AuthorizationDenied):
        adviser.dashboard.advising_summary(learner_id)


def test_student_crud_shared_state_and_undo_after_restart(installation):
    database, _, _ = installation
    _, password = add_account(installation, "sample-student", "Student")
    _, peer_password = add_account(installation, "sample-peer", "Student")
    student = sign_in(database, "sample-student", password)
    workspace = student.workspace
    today = date.today()
    assert workspace.dashboard.refresh()
    course = workspace.courses.create_course("LEARN", "Learning Lab").record
    assert (
        workspace.courses.update_course(course.course_id, "LEARN", "Revised Lab").record.course_id
        == course.course_id
    )
    topic = workspace.topics.create_topic(course.course_id, "Sample topic", 4).record
    topic = workspace.topics.update_topic(topic.topic_id, "Revised topic", 4, None).record
    assert workspace.topics.load_topics(course.course_id, "revised")
    result = workspace.assessments.record_assessment_result(
        topic.topic_id, "Quiz", today, 50
    ).record
    retake = workspace.assessments.record_assessment_result(
        topic.topic_id, "Quiz", today, 75, 2
    ).record
    corrected = workspace.assessments.update_assessment_result(
        retake.result_id, "Quiz", today, 80, 2
    )
    assert corrected.record.result_id == retake.result_id

    preview = workspace.planner.preview_plan(today, 45)
    assert preview.allocations and preview.allocations[0].explanation
    (session,) = workspace.planner.save_plan().sessions
    assert workspace.planner.change_session_status(session.session_id, SessionStatus.IN_PROGRESS)
    assert workspace.planner.change_session_status(session.session_id, SessionStatus.COMPLETED, 32)
    assert workspace.dashboard.summary.completed_study_minutes == 32
    workspace.settings.daily_budget_minutes, workspace.settings.theme = 55, "dark"
    assert workspace.settings.save_preferences() == PreferencesView(55, "dark")
    assert workspace.planner.default_budget_minutes == 55
    deleted = workspace.assessments.delete_assessment_result(retake.result_id)
    assert workspace.undo.recent_undo_id == deleted.undo_id
    assert workspace.dashboard.summary.average_mastery_percent == 50
    old_services = student.accounts.workspace_services()
    assert student.sign_out() and student.workspace is None
    with pytest.raises(SessionUnavailableError):
        old_services.courses.get_course(course.course_id)

    peer = sign_in(database, "sample-peer", peer_password).accounts.workspace_services()
    with pytest.raises(AuthorizationDenied):
        peer.courses.get_course(course.course_id)
    with pytest.raises(NotFoundError):
        peer.undo.undo(deleted.undo_id)

    restarted = sign_in(database, "sample-student", password)
    workspace = restarted.workspace
    assert workspace.courses.load_courses("revised lab")
    assert workspace.courses.courses[0].course_id == course.course_id
    assert workspace.settings.load_preferences() == PreferencesView(55, "dark")
    assert (
        workspace.dashboard.refresh() and workspace.dashboard.summary.completed_study_minutes == 32
    )
    assert workspace.assessments.load_results(topic.topic_id)
    assert [row.result_id for row in workspace.assessments.results] == [result.result_id]
    assert workspace.undo.load_available()
    assert deleted.undo_id in [action.undo_id for action in workspace.undo.available_actions]
    assert workspace.undo.undo(deleted.undo_id)
    assert {row.result_id for row in workspace.assessments.results} == {
        result.result_id,
        retake.result_id,
    }
    assert workspace.dashboard.summary.average_mastery_percent == 65
    assert workspace.undo.undo(deleted.undo_id) is None
    assert restarted.sign_out()


def test_undo_move_and_missed_replacement_preserves_session_history(installation):
    database, _, _ = installation
    _, password = add_account(installation, "sample-student", "Student")
    student = sign_in(database, "sample-student", password)
    services = student.accounts.workspace_services()
    course = services.courses.create_course(CourseDraft(code="UNDO", name="Sample course")).record
    topic = services.topics.create_topic(course.course_id, TopicDraft(title="Sample topic")).record
    today, tomorrow = date.today(), date.today() + timedelta(days=1)
    original = services.planner.create_session(
        topic.topic_id, SessionDraft(scheduled_date=today, planned_minutes=25)
    ).record
    moved = services.planner.reschedule_session(
        original.session_id, SessionDraft(scheduled_date=tomorrow, planned_minutes=30)
    )
    assert student.sign_out()
    services = sign_in(database, "sample-student", password).accounts.workspace_services()
    services.undo.undo(moved.undo_id)
    assert services.planner.get_session(original.session_id) == original

    missed = services.planner.change_session_status(original.session_id, SessionStatus.MISSED)
    replacement = services.planner.reschedule_session(
        original.session_id, SessionDraft(scheduled_date=tomorrow, planned_minutes=30)
    )
    assert replacement.record.rescheduled_from_id == original.session_id
    with pytest.raises(ConflictError, match="Withdraw the replacement"):
        services.undo.undo(missed.undo_id)
    services.undo.undo(replacement.undo_id)
    assert services.planner.get_session(original.session_id).status == SessionStatus.MISSED
    services.undo.undo(missed.undo_id)
    assert services.planner.get_session(original.session_id) == original

    removed = services.planner.delete_session(original.session_id)
    conflicting = services.planner.create_session(
        topic.topic_id, SessionDraft(scheduled_date=today, planned_minutes=40)
    ).record
    with pytest.raises(ConflictError, match="conflict"):
        services.undo.undo(removed.undo_id)
    assert services.planner.get_session(conflicting.session_id).planned_minutes == 40


def test_plan_batch_rolls_back_and_concurrent_save_respects_budget(installation):
    database, admin, confirmation = installation
    first = admin.accounts.workspace_services()
    second = sign_in(database, "sample-admin", confirmation).accounts.workspace_services()
    course = first.courses.create_course(CourseDraft(code="BATCH", name="Sample course")).record
    for title in ("First topic", "Second topic", "Third topic"):
        first.topics.create_topic(course.course_id, TopicDraft(title=title))
    today = date.today()
    topic_id = first.topics.list_topics(course.course_id)[0].topic_id
    reservation = first.planner.create_session(
        topic_id, SessionDraft(scheduled_date=today, planned_minutes=15)
    ).record
    original = first.planner.preview_plan(today, 75)
    assert original.reserved_minutes == 15 and len(original.allocations) == 2
    second_id = original.allocations[1].topic_id
    with sqlite_transaction(database) as connection:
        assert type(second_id) is int
        connection.execute(f"""
            CREATE TRIGGER reject_second BEFORE INSERT ON study_sessions
            WHEN NEW.topic_id = {second_id} BEGIN SELECT RAISE(ABORT, 'fixture'); END
            """)
    with pytest.raises(PersistenceError):
        first.planner.save_plan(original)
    assert first.planner.list_sessions(today) == [reservation]
    with sqlite_transaction(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM saved_plans").fetchone() == (0,)
        connection.execute("DROP TRIGGER reject_second")

    other = second.planner.preview_plan(today, 75)

    def save(service, preview):
        try:
            return service.planner.save_plan(preview)
        except StalePlanError:
            return None

    with ThreadPoolExecutor(max_workers=2) as workers:
        jobs = ((first, original), (second, other))
        futures = [workers.submit(save, service, preview) for service, preview in jobs]
        outcomes = [job.result(timeout=10) for job in futures]
    assert outcomes.count(None) == 1
    winner = next(index for index, outcome in enumerate(outcomes) if outcome is not None)
    assert first.planner.save_plan(jobs[winner][1]) == outcomes[winner]
    assert sum(row.planned_minutes for row in first.planner.list_sessions(today)) == 75
    with pytest.raises(ConflictError):
        first.planner.create_session(
            topic_id, SessionDraft(scheduled_date=today, planned_minutes=1)
        )


def test_plan_staleness_detects_confirmed_changes_with_identical_allocations(installation):
    _, admin, _ = installation
    services = admin.accounts.workspace_services()
    course = services.courses.create_course(CourseDraft(code="FRESH", name="Sample course")).record
    services.topics.create_topic(course.course_id, TopicDraft(title="Sample topic"))
    before = services.planner.preview_plan(date.today(), 30)
    services.courses.update_course(
        course.course_id,
        CourseDraft(code="FRESH", name="Sample course", description="Changed description"),
    )
    assert services.planner.preview_plan(date.today(), 30).allocations == before.allocations
    with pytest.raises(StalePlanError):
        services.planner.save_plan(before)
    after = services.planner.preview_plan(date.today(), 30)
    services.preferences.save_preferences(PreferencesInput(33, "dark"))
    with pytest.raises(StalePlanError):
        services.planner.save_plan(after)


def test_authenticated_backup_and_disposable_cli_restore(installation, tmp_path):
    database, admin, confirmation = installation
    _, password = add_account(installation, "sample-student", "Student")
    _, auditor_password = add_account(installation, "sample-auditor", "Auditor")
    student = sign_in(database, "sample-student", password).accounts.workspace_services()
    course = student.courses.create_course(CourseDraft(code="SAFE", name="Sample course")).record
    student.topics.create_topic(course.course_id, TopicDraft(title="Sample topic"))
    student.preferences.save_preferences(PreferencesInput(55, "dark"))
    archive = tmp_path / "verified.zip"
    assert admin.accounts.create_backup(archive, confirmation=confirmation) == archive
    with ZipFile(archive) as backup:
        assert set(backup.namelist()) == {"manifest.json", "studyforge.db"}
        manifest = json.loads(backup.read("manifest.json"))
        assert set(manifest) == {"version", "binding", "size", "sha256", "mac"}
    with pytest.raises(PersistenceError, match="already exist"):
        admin.accounts.create_backup(archive, confirmation=confirmation)

    target = tmp_path / "restored"
    key_file = database.parent / KEY_FILENAME
    cli = Path(__file__).resolve().parents[1] / "src" / "recovery_cli.py"
    restored = subprocess.run(
        [
            sys.executable,
            "-B",
            str(cli),
            "restore",
            "--archive",
            str(archive),
            "--target",
            str(target),
            "--key-file",
            str(key_file),
        ],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert restored.returncode == 0, restored.stderr
    restored_db = target / "studyforge.db"
    assert not (target / KEY_FILENAME).exists()
    with sqlite_transaction(restored_db) as connection:
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT COUNT(*) FROM desktop_sessions").fetchone() == (0,)
        with sqlite_transaction(database) as source:
            for table in ("users", "user_roles", "courses", "topics", "study_preferences"):
                statement = f"SELECT * FROM {table} ORDER BY 1, 2"
                assert (
                    connection.execute(statement).fetchall() == source.execute(statement).fetchall()
                )
    keys = load_recovery_keys(key_file)
    with pytest.raises(PersistenceError, match="new directory"):
        restore_archive(archive, target, keys)

    signed_in_keys = json.loads(key_file.read_text(encoding="utf-8"))
    (target / KEY_FILENAME).touch(mode=0o600)
    (target / KEY_FILENAME).write_text(json.dumps(signed_in_keys), encoding="utf-8")
    copy = sign_in(restored_db, "sample-student", password).accounts.workspace_services()
    assert copy.courses.list_courses("safe") == [course]
    assert copy.topics.list_topics(course.course_id)[0].title == "Sample topic"
    assert copy.preferences.get_preferences() == PreferencesView(55, "dark")
    auditor = sign_in(restored_db, "sample-auditor", auditor_password)
    assert auditor.accounts.verify_audit()
    events = auditor.accounts.audit_entries()
    assert {"backup.request", "backup.restore", "course.create"} <= {
        event.action for event in events
    }
    assert student.courses.get_course(course.course_id) == course


def test_restore_rejects_modified_database_and_wrong_keys(installation, tmp_path):
    database, admin, confirmation = installation
    archive = admin.accounts.create_backup(tmp_path / "intact.zip", confirmation=confirmation)
    keys = load_recovery_keys(database.parent / KEY_FILENAME)
    modified = tmp_path / "modified.zip"
    with ZipFile(archive) as good, ZipFile(modified, "w") as bad:
        original = good.read("studyforge.db")
        bad.writestr("studyforge.db", original[:-1] + bytes([original[-1] ^ 1]))
        bad.writestr("manifest.json", good.read("manifest.json"))
    target = tmp_path / "rejected"
    with pytest.raises(PersistenceError, match="validate"):
        restore_archive(modified, target, keys)
    assert not target.exists()
    wrong_db = tmp_path / "different-installation" / "studyforge.db"
    other = DesktopLifecycle(build_accounts, database=wrong_db)
    assert other.start() is DesktopPhase.FIRST_RUN_SETUP
    wrong = load_recovery_keys(wrong_db.parent / KEY_FILENAME)
    with pytest.raises(PersistenceError, match="validate"):
        restore_archive(archive, target, wrong)
    assert not target.exists()


def test_backup_and_audit_cli_require_authorized_accounts(installation, tmp_path, monkeypatch):
    database, _, confirmation = installation
    _, student_password = add_account(installation, "sample-student", "Student")
    _, auditor_password = add_account(installation, "sample-auditor", "Auditor")
    archive = tmp_path / "console.zip"

    def command(username, password, *args):
        monkeypatch.setattr("builtins.input", lambda prompt: username)
        monkeypatch.setattr(recovery_cli, "getpass", lambda prompt: password)
        monkeypatch.setattr(
            sys, "argv", ["recovery_cli.py", *args, "--data-dir", str(database.parent)]
        )
        return recovery_cli.main()

    assert command("sample-student", student_password, "backup", "--output", str(archive)) == 1
    assert not archive.exists()
    assert command("sample-admin", confirmation, "backup", "--output", str(archive)) == 0
    assert archive.is_file()
    assert command("sample-admin", confirmation, "verify-audit") == 1
    assert command("sample-auditor", auditor_password, "verify-audit") == 0


def test_audit_cli_keeps_a_failed_verdict_when_sign_out_reports_an_error(
    tmp_path, monkeypatch, capsys
):
    accounts = Mock(spec=DesktopAccounts)
    accounts.verify_audit_detailed.return_value = AuditVerification(
        status=AuditVerificationStatus.INVALID,
        first_invalid_entry_id=3,
        reason=AuditFailure.MISSING_ENTRY,
        verified_entries=2,
    )
    accounts.sign_out.side_effect = PersistenceError("Fictional sign-out error.")
    monkeypatch.setattr(recovery_cli, "_sign_in", lambda *_: (accounts, ""))
    monkeypatch.setattr(
        sys, "argv", ["recovery_cli.py", "verify-audit", "--data-dir", str(tmp_path)]
    )

    assert recovery_cli.main() == 1
    accounts.sign_out.assert_called_once_with()
    captured = capsys.readouterr()
    assert "Missing audit record at entry #3." in captured.err
    assert "Fictional sign-out error." not in captured.err
    assert captured.out == ""
