"""Seed fictional StudyForge records in a new local installation."""

import argparse
import os
import sys
import warnings
from datetime import date, timedelta
from getpass import GetPassWarning, getpass
from pathlib import Path

from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from security.accounts import build_accounts
from security.keys import AUDIT_KEY_ENV, FIELD_KEY_ENV
from security.recovery import DATABASE_FILENAME
from services.academic_contracts import (
    AssessmentResultDraft,
    CourseDraft,
    PreferencesInput,
    SessionDraft,
    SessionStatus,
    TopicDraft,
)
from services.account_port import DesktopAccounts, WorkspaceServices
from services.application_errors import ApplicationError, PersistenceError, ValidationError

_ACCOUNTS = {
    "Administrator": "demo-admin",
    "Student": "demo-student",
    "Academic Adviser": "demo-adviser",
    "Auditor": "demo-auditor",
}


def _new_data_path(directory: Path) -> Path:
    """Reject existing or in-repository destinations before provisioning."""
    directory = directory.expanduser().resolve()
    if directory.exists() or any((parent / ".git").exists() for parent in directory.parents):
        raise ValidationError("Choose a new demo directory outside the source repository.")
    if AUDIT_KEY_ENV in os.environ or FIELD_KEY_ENV in os.environ:
        raise ValidationError("Unset the installation key variables in this terminal for the demo.")
    return directory


def _prompt_passwords() -> dict[str, str]:
    """Collect one confirmed password per role using hidden input."""
    passwords = {}
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        for role, username in _ACCOUNTS.items():
            password = getpass(f"Choose a password for {username} (input hidden): ")
            if password != getpass(f"Confirm the password for {username}: "):
                raise ValidationError(f"The passwords for {username} do not match.")
            passwords[role] = password
    return passwords


def _seed_accounts(accounts: DesktopAccounts, passwords: dict[str, str]) -> None:
    """Provision demo roles and learner assignment through the administrator's session."""
    administrator = passwords["Administrator"]
    accounts.create_first_administrator(
        username=_ACCOUNTS["Administrator"],
        display_name="Fictional Administrator",
        password=administrator,
    )
    accounts.sign_in(username=_ACCOUNTS["Administrator"], password=administrator)
    try:
        user_ids = {}
        for role in ("Student", "Academic Adviser", "Auditor"):
            user_id = accounts.create_account(
                username=_ACCOUNTS[role],
                display_name=f"Fictional {role}",
                password=passwords[role],
                confirmation=administrator,
            )
            accounts.assign_roles(user_id, {role}, confirmation=administrator)
            user_ids[role] = user_id
        accounts.assign_adviser(
            user_ids["Academic Adviser"], user_ids["Student"], confirmation=administrator
        )
    finally:
        accounts.sign_out()


def _seed_learning(services: WorkspaceServices, today: date) -> None:
    """Create demo academic records and submit a plan for the assigned adviser."""
    courses = services.courses
    topics = services.topics
    discrete = courses.create_course(CourseDraft(code="DEMO-CS", name="Discrete Structures")).record
    statistics = courses.create_course(
        CourseDraft(code="DEMO-STAT", name="Introductory Statistics")
    ).record
    graph = topics.create_topic(
        discrete.course_id,
        TopicDraft(
            title="Graph traversal", difficulty=4, next_assessment_on=today + timedelta(days=2)
        ),
    ).record
    proof = topics.create_topic(
        discrete.course_id,
        TopicDraft(
            title="Proof methods", difficulty=3, next_assessment_on=today + timedelta(days=6)
        ),
    ).record
    topics.create_topic(statistics.course_id, TopicDraft(title="Sampling"))
    for topic, scores in ((graph, (45, 54, 63)), (proof, (82, 87, 92))):
        for offset, score in enumerate(scores, 1):
            services.assessments.record_assessment_result(
                topic.topic_id,
                AssessmentResultDraft(
                    assessment_name=f"Fictional practice {offset}",
                    attempted_on=today - timedelta(days=4 - offset),
                    score_percent=score,
                ),
            )

    services.preferences.save_preferences(PreferencesInput(daily_budget_minutes=75))
    planner = services.planner
    practice = planner.create_session(
        graph.topic_id, SessionDraft(scheduled_date=today, planned_minutes=25)
    ).record
    planner.change_session_status(practice.session_id, SessionStatus.IN_PROGRESS)
    planner.change_session_status(practice.session_id, SessionStatus.COMPLETED, actual_minutes=20)
    preview = planner.preview_plan(today + timedelta(days=1), 75)
    planner.save_plan(preview)
    planner.submit_plan(preview.preview_ref)


def main() -> int:
    """Prompt for demo credentials, create an isolated installation, and report success."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="New directory for demo data")
    args = parser.parse_args()
    try:
        directory = _new_data_path(args.data_dir)
        passwords = _prompt_passwords()
        directory.mkdir(mode=0o700)
        lifecycle = DesktopLifecycle(build_accounts, database=directory / DATABASE_FILENAME)
        if lifecycle.start() is not DesktopPhase.FIRST_RUN_SETUP or lifecycle.accounts is None:
            raise PersistenceError(
                lifecycle.error or "Could not prepare a fresh demo installation."
            )
        accounts = lifecycle.accounts
        _seed_accounts(accounts, passwords)
        accounts.sign_in(username=_ACCOUNTS["Student"], password=passwords["Student"])
        try:
            _seed_learning(accounts.workspace_services(), date.today())
        finally:
            accounts.sign_out()
    except GetPassWarning:
        print("Use an interactive terminal with hidden password input.", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("Demo setup cancelled.", file=sys.stderr)
        return 1
    except OSError:
        print(
            "Could not create a new demo directory. Check the parent folder and permissions.",
            file=sys.stderr,
        )
        return 1
    except ApplicationError as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Fictional demo data created. Sign in using one of these accounts:")
    for role, username in _ACCOUNTS.items():
        print(f"{role}: {username}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
