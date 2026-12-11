"""Desktop startup, presentation state, and workspace disposal."""

from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

from app_logging import logger
from data.db import initialize_database
from data.paths import database_path
from services.account_port import (
    AccountEntry,
    DesktopAccounts,
    RegistrationUnavailableError,
    StudentRegistration,
    WorkspaceServices,
)
from services.application_errors import ApplicationError
from workspace import AcademicWorkspace

type AccountFactory = Callable[[Path], DesktopAccounts]


class DesktopPhase(StrEnum):
    """States the desktop shell can render during its lifecycle."""

    INITIALIZING = "initializing"
    FIRST_RUN_SETUP = "first_run_setup"
    SIGN_IN_REQUIRED = "sign_in_required"
    WORKSPACE_AVAILABLE = "workspace_available"
    SIGNED_OUT = "signed_out"
    STARTUP_FAILED = "startup_failed"


class DesktopLifecycle:
    """Coordinate desktop routes through a supplied account service.

    Call commands sequentially from the desktop shell. The shell owns screen
    mounting and removes the old views whenever the workspace is disposed.
    The account factory receives the path before SQLite initialization so the
    key preflight sees whether the database already exists.
    """

    def __init__(
        self, account_factory: AccountFactory | None = None, *, database: Path | None = None
    ) -> None:
        self._account_factory = account_factory
        self._database = database
        self._accounts: DesktopAccounts | None = None
        self.phase = DesktopPhase.INITIALIZING
        self.workspace: AcademicWorkspace | None = None
        self.error: str | None = None

    @property
    def accounts(self) -> DesktopAccounts | None:
        """Return the initialized account port for the assigned account screens."""
        return self._accounts

    def start(self) -> DesktopPhase:
        """Prepare account dependencies, initialize SQLite, and request the entry route."""
        if self.phase != DesktopPhase.INITIALIZING:
            return self.phase
        if self._account_factory is None:
            return self._startup_failure("The StudyForge account service is unavailable.")
        try:
            path = self._database if self._database is not None else database_path()
        except (OSError, ValueError):
            return self._startup_failure("The StudyForge database location is unavailable.")
        try:
            accounts = self._account_factory(path)
            if accounts is None:
                return self._startup_failure("The StudyForge account service is unavailable.")
            initialize_database(path)
        except ApplicationError as error:
            return self._startup_failure(str(error))
        self._accounts = accounts
        return self.refresh_entry()

    def refresh_entry(self) -> DesktopPhase:
        """Ask for the entry route again after first-run setup has been submitted."""
        if self._accounts is None or self.workspace is not None:
            return self.phase
        try:
            route = self._accounts.entry_route()
        except ApplicationError as error:
            return self._startup_failure(str(error))
        if route is AccountEntry.FIRST_RUN_SETUP:
            self.phase = DesktopPhase.FIRST_RUN_SETUP
        elif route is AccountEntry.SIGN_IN:
            self.phase = DesktopPhase.SIGN_IN_REQUIRED
        else:
            return self._startup_failure("The StudyForge account service returned no entry route.")
        self.error = None
        return self.phase

    def student_registration_available(self) -> bool:
        """Report whether the signed-out view can offer Student registration."""
        return (
            self._accounts is not None
            and self.phase in (DesktopPhase.SIGN_IN_REQUIRED, DesktopPhase.SIGNED_OUT)
            and self._accounts.student_registration_available()
        )

    def register_student(self, request: StudentRegistration) -> None:
        """Submit Student onboarding and return to sign-in on success."""
        if self._accounts is None or self.phase not in (
            DesktopPhase.SIGN_IN_REQUIRED,
            DesktopPhase.SIGNED_OUT,
        ):
            raise RegistrationUnavailableError("Open the sign-in screen to register.")
        self._accounts.register_student(request)
        self.phase = DesktopPhase.SIGN_IN_REQUIRED
        self.error = None

    def open_workspace(self) -> AcademicWorkspace | None:
        """Compose a workspace when the account service provides protected services."""
        if self._accounts is None or self.phase not in (
            DesktopPhase.SIGN_IN_REQUIRED,
            DesktopPhase.SIGNED_OUT,
        ):
            return None
        try:
            services = self._accounts.workspace_services()
            if not isinstance(services, WorkspaceServices):
                self.error = "The StudyForge workspace services are incomplete."
                return None
            permissions = self._accounts.current_permissions()
        except ApplicationError as error:
            self.error = str(error)
            return None
        workspace = AcademicWorkspace(services)
        if "preferences:read" in permissions:
            workspace.settings.load_preferences()
        self.workspace = workspace
        self.phase = DesktopPhase.WORKSPACE_AVAILABLE
        self.error = None
        return self.workspace

    def require_sign_in(self, message: str | None = None) -> None:
        """Dispose the workspace when the account service requests a fresh sign-in."""
        if self._accounts is not None and self.workspace is not None:
            self._dispose_workspace()
            self.phase = DesktopPhase.SIGN_IN_REQUIRED
            self.error = message

    def sign_out(self) -> bool:
        """Remove local workspace state and ask the account service to end its session."""
        if self._accounts is None or self.workspace is None:
            return False
        self._dispose_workspace()
        try:
            self._accounts.sign_out()
        except ApplicationError as error:
            self._startup_failure(str(error))
            return False
        self.phase = DesktopPhase.SIGNED_OUT
        self.error = None
        return True

    def _dispose_workspace(self) -> None:
        workspace, self.workspace = self.workspace, None
        if workspace is not None:
            workspace.close()

    def _startup_failure(self, message: str) -> DesktopPhase:
        logger.error("StudyForge could not initialize or close its desktop session.")
        self._accounts = None
        self.phase = DesktopPhase.STARTUP_FAILED
        self.error = message
        return self.phase
