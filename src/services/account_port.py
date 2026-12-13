"""Application-facing interfaces for the production desktop account service."""

from dataclasses import dataclass, field, fields
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from services.ai_port import AIStudyService
from services.application_errors import ApplicationError
from services.assessment_port import AssessmentService
from services.course_port import CourseService
from services.dashboard_port import DashboardService
from services.planner_port import PlannerService
from services.preferences_port import PreferencesService
from services.topic_port import TopicService
from services.undo_port import UndoService

MAX_PROFILE_PICTURE_BYTES = 2 * 1024 * 1024


class AccountEntry(StrEnum):
    """Initial account screen selected by the account service."""

    FIRST_RUN_SETUP = "first_run_setup"
    SIGN_IN = "sign_in"


class RegistrationUnavailableError(ApplicationError):
    """Student registration is unavailable for the current installation or screen."""


class RegistrationRateLimitedError(ApplicationError):
    """The installation has reached its current registration attempt limit."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StudentRegistration:
    """Credentials for a Student account created through the signed-out flow."""

    username: str
    display_name: str = field(repr=False)
    password: str = field(repr=False)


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
    ai: AIStudyService | None = None

    def __post_init__(self) -> None:
        if any(
            getattr(self, service.name) is None for service in fields(self) if service.name != "ai"
        ):
            raise ApplicationError("The StudyForge workspace services are incomplete.")


@dataclass(frozen=True)
class AccountView:
    """Account details returned only through the administrator interface."""

    user_id: int
    username: str
    display_name: str
    is_active: bool
    roles: tuple[str, ...]


@dataclass(frozen=True)
class AuditEventView:
    """Read-only audit data for presentation to an authorized auditor."""

    event_id: int
    occurred_at: int
    actor_id: int | None
    action: str
    outcome: str
    resource_type: str | None
    resource_id: int | None


class AuditVerificationStatus(StrEnum):
    """Overall outcome of a read-only audit check."""

    VERIFIED = "verified"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"


class AuditFailure(StrEnum):
    """Safe categories without audit payloads or cryptographic material."""

    MISSING_ENTRY = "missing_entry"
    ENTRY_SEQUENCE_MISMATCH = "entry_sequence_mismatch"
    PREVIOUS_LINK_MISMATCH = "previous_link_mismatch"
    ENTRY_INTEGRITY_MISMATCH = "entry_integrity_mismatch"
    CHECKPOINT_INTEGRITY_FAILURE = "checkpoint_integrity_failure"
    CHECKPOINT_ENTRY_MISMATCH = "checkpoint_entry_mismatch"
    CHECKPOINT_MISSING_HISTORY = "checkpoint_missing_history"
    VERIFICATION_UNAVAILABLE = "verification_unavailable"


_AUDIT_FAILURE_MESSAGES = {
    AuditFailure.MISSING_ENTRY: "Missing audit record",
    AuditFailure.ENTRY_SEQUENCE_MISMATCH: "Unexpected entry ID",
    AuditFailure.PREVIOUS_LINK_MISMATCH: "Previous-entry link mismatch",
    AuditFailure.ENTRY_INTEGRITY_MISMATCH: "Entry integrity mismatch",
    AuditFailure.CHECKPOINT_INTEGRITY_FAILURE: "The audit checkpoint could not be authenticated",
    AuditFailure.CHECKPOINT_ENTRY_MISMATCH: "Stored history differs from the audit checkpoint",
    AuditFailure.CHECKPOINT_MISSING_HISTORY: "Missing sealed audit history",
    AuditFailure.VERIFICATION_UNAVAILABLE: "Audit verification is unavailable",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditVerification:
    """Return the first supported finding and the number of verified chain entries."""

    status: AuditVerificationStatus
    verified_entries: int
    first_invalid_entry_id: int | None = None
    reason: AuditFailure | None = None

    @property
    def message(self) -> str:
        """Describe the outcome using fixed text and an identifiable entry ID."""
        if self.status is AuditVerificationStatus.VERIFIED:
            return "Audit integrity verified."
        if self.reason is None:
            return "Audit integrity check failed. Entry unknown."
        detail = _AUDIT_FAILURE_MESSAGES[self.reason]
        if self.first_invalid_entry_id is None:
            return f"{detail}. Entry unknown."
        return f"{detail} at entry #{self.first_invalid_entry_id}."


class DesktopAccounts(Protocol):
    """Account operations enforced by the production security boundary."""

    def entry_route(self) -> AccountEntry:
        """Report whether first-run setup or sign-in is required."""
        ...

    def create_first_administrator(
        self, *, username: str, display_name: str, password: str
    ) -> None:
        """Complete first-run setup or raise a user-safe application error."""
        ...

    def student_registration_available(self) -> bool:
        """Report whether the installation currently allows Student registration."""
        ...

    def register_student(self, request: StudentRegistration) -> None:
        """Create an active Student account without starting a session."""
        ...

    def set_student_registration(self, enabled: bool, *, confirmation: str) -> None:
        """Change installation policy after confirming the administrator's password."""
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

    def current_permissions(self) -> frozenset[str]:
        """Return a live permission snapshot for navigation and presentation."""
        ...

    def profile_picture(self) -> bytes | None:
        """Return the signed-in account's picture, if it has one."""
        ...

    def set_profile_picture(self, picture: bytes) -> None:
        """Validate and replace the signed-in account's picture."""
        ...

    def remove_profile_picture(self) -> None:
        """Remove the signed-in account's picture."""
        ...

    def sign_out(self) -> None:
        """End the current session and revoke its access through the account boundary."""
        ...

    def list_accounts(self, search: str = "") -> list[AccountView]:
        """List accounts with masked display names under live administrator permission."""
        ...

    def get_account(self, user_id: int) -> AccountView:
        """Read one account with a masked display name."""
        ...

    def reveal_account_name(self, user_id: int, *, confirmation: str) -> str:
        """Reveal one confidential display name after fresh password confirmation."""
        ...

    def create_account(
        self, *, username: str, display_name: str, password: str, confirmation: str
    ) -> int:
        """Create an account after confirming the current administrator's password."""
        ...

    def update_account(self, user_id: int, *, display_name: str, confirmation: str) -> AccountView:
        """Update the approved editable account field after reauthentication."""
        ...

    def set_account_active(self, user_id: int, active: bool, *, confirmation: str) -> None:
        """Change another account's status and revoke sessions on deactivation."""
        ...

    def reset_password(self, user_id: int, password: str, *, confirmation: str) -> None:
        """Reset an account password and revoke old sessions."""
        ...

    def assign_roles(self, user_id: int, role_names: set[str], *, confirmation: str) -> None:
        """Replace another account's roles, with an empty set revoking all roles."""
        ...

    def assign_adviser(self, adviser_id: int, learner_id: int, *, confirmation: str) -> None:
        """Assign a distinct active adviser and learner."""
        ...

    def unassign_adviser(self, adviser_id: int, learner_id: int, *, confirmation: str) -> None:
        """Remove an adviser assignment under the administrator's live permission."""
        ...

    def audit_entries(self) -> tuple[AuditEventView, ...]:
        """Read audit events using the auditor permission."""
        ...

    def verify_audit(self) -> bool:
        """Verify the retained audit chain and the external checkpoint."""
        ...

    def verify_audit_detailed(self) -> AuditVerification:
        """Report the authorized audit diagnosis without changing stored history."""
        ...

    def create_backup(self, destination: Path, *, confirmation: str) -> Path:
        """Export a verified backup after confirming the administrator's password."""
        ...
