"""Verify isolated fictional demo seeding through the production service ports."""

import secrets
import sys

from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from ml.contracts import RiskSource
from scripts import seed_demo
from security.accounts import build_accounts
from security.keys import AUDIT_KEY_ENV, FIELD_KEY_ENV, KEY_FILENAME
from services.academic_contracts import SessionStatus


def _invoke(directory, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["seed_demo.py", "--data-dir", str(directory)])
    return seed_demo.main()


def _sign_in(directory, username, password):
    lifecycle = DesktopLifecycle(build_accounts, database=directory / "studyforge.db")
    assert lifecycle.start() is DesktopPhase.SIGN_IN_REQUIRED
    assert lifecycle.accounts is not None
    lifecycle.accounts.sign_in(username=username, password=password)
    return lifecycle.accounts


def test_demo_seed_supports_student_adviser_and_auditor(tmp_path, monkeypatch, capsys):
    for variable in (AUDIT_KEY_ENV, FIELD_KEY_ENV):
        monkeypatch.delenv(variable, raising=False)
    passwords = {role: secrets.token_urlsafe(24) for role in seed_demo._ACCOUNTS}
    entered = iter(password for password in passwords.values() for _ in range(2))
    monkeypatch.setattr(seed_demo, "getpass", lambda _: next(entered))
    directory = tmp_path / "fictional-installation"
    assert _invoke(directory, monkeypatch) == 0
    output = capsys.readouterr().out
    assert not any(password in output for password in passwords.values())
    assert (directory / KEY_FILENAME).is_file()
    assert all(username in output for username in seed_demo._ACCOUNTS.values())

    admin = _sign_in(directory, "demo-admin", passwords["Administrator"])
    accounts = {record.username: record for record in admin.list_accounts()}
    assert {record.roles[0] for record in accounts.values()} == passwords.keys()
    admin.sign_out()

    student = _sign_in(directory, "demo-student", passwords["Student"])
    services = student.workspace_services()
    assert len(services.courses.list_courses()) == 2
    assert (
        sum(row.prediction.source is RiskSource.MODEL for row in services.planner.rank_topics())
        == 2
    )
    assert {row.status for row in services.planner.list_sessions()} == {
        SessionStatus.PLANNED,
        SessionStatus.COMPLETED,
    }
    assert services.preferences.get_preferences().daily_budget_minutes == 75
    assert services.dashboard.get_dashboard().summary.completed_study_minutes == 20
    student.sign_out()

    adviser = _sign_in(directory, "demo-adviser", passwords["Academic Adviser"])
    adviser_services = adviser.workspace_services()
    (learner,) = adviser_services.dashboard.list_assigned_learners()
    assert learner.learner_id == accounts["demo-student"].user_id
    (submission,) = adviser_services.planner.advising_submissions(learner.learner_id)
    assert submission.decision is None and submission.allocations
    adviser.sign_out()

    auditor = _sign_in(directory, "demo-auditor", passwords["Auditor"])
    assert auditor.verify_audit()
    auditor.sign_out()

    database = directory / "studyforge.db"
    before = database.read_bytes()
    assert _invoke(directory, monkeypatch) == 1
    assert database.read_bytes() == before


def test_seed_rejects_destination_in_git_working_tree(tmp_path, monkeypatch, capsys):
    (tmp_path / ".git").mkdir()
    target = tmp_path / "demo"
    assert _invoke(target, monkeypatch) == 1
    assert "outside the source repository" in capsys.readouterr().err
    assert not target.exists()


def test_seed_rejects_production_key_environment(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(AUDIT_KEY_ENV, "fictional-local-example")
    target = tmp_path / "demo"
    assert _invoke(target, monkeypatch) == 1
    assert "Unset the installation key variables" in capsys.readouterr().err
    assert not target.exists()
