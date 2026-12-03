"""Application-facing interfaces for the human-authored desktop account service."""

from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Protocol

from services.application_errors import ApplicationError
from services.assessment_port import AssessmentService
from services.course_port import CourseService
from services.dashboard_port import DashboardService
from services.planner_port import PlannerService
from services.preferences_port import PreferencesService
from services.topic_port import TopicService
from services.undo_port import UndoService


class AccountEntry(StrEnum):
    """Initial account screen selected by the account service."""

    FIRST_RUN_SETUP = "first_run_setup"
    SIGN_IN = "sign_in"


@dataclass(frozen=True, kw_only=True)
class WorkspaceServices:
    """Protected service implementations supplied for the current session."""

    courses: CourseService
    topics: TopicService
    assessments: AssessmentService
    planner: PlannerService
    preferences: PreferencesService
    undo: UndoService
    dashboard: DashboardService

    def __post_init__(self) -> None:
        if any(getattr(self, service.name) is None for service in fields(self)):
            raise ApplicationError("The StudyForge workspace services are incomplete.")


class DesktopAccounts(Protocol):
    """Account operations implemented and enforced by the human backend lead."""

    def entry_route(self) -> AccountEntry:
        """Report whether first-run setup or sign-in is required."""
        ...

    def create_first_administrator(
        self, *, username: str, display_name: str, password: str
    ) -> None:
        """Complete first-run setup or raise a user-safe application error."""
        ...

    def sign_in(self, *, username: str, password: str) -> None:
        """Establish the current account session or raise a user-safe application error."""
        ...

    def reauthenticate(self, *, password: str) -> None:
        """Confirm the current account when a protected action requests reauthentication."""
        ...

    def workspace_services(self) -> WorkspaceServices:
        """Validate the current session and supply its protected services, or raise an error."""
        ...

    def sign_out(self) -> None:
        """End the current session and revoke its access through the account boundary."""
        ...
