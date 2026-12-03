"""Concrete desktop accounts, initial administrator setup, and protected administration."""

import hmac
import re
import sqlite3
from pathlib import Path
from threading import RLock

from data.account_repository import AccountRepository
from data.audit_repository import AuditEntry, AuditRepository
from data.authorization_repository import AuthorizationRepository
from data.sqlite_connection import sqlite_transaction
from security.audit import AuditLog
from security.audit_checkpoint import CHECKPOINT_FILENAME, AuditCheckpoint
from security.authentication import Authentication, SessionUnavailableError, hash_password
from security.authorization import ROLE_GRANTS, AuthorizationDenied, compatible_roles
from security.keys import InstallationKeys, load_installation_keys
from security.protected_operations import ProtectedOperations
from services.account_port import AccountEntry, DesktopAccounts, WorkspaceServices
from services.application_errors import (
    ConflictError,
    NotFoundError,
    PersistenceError,
    ValidationError,
)
from services.production_academic import AcademicServices

_USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{2,63}")


class ProductionAccounts:
    """Own a desktop session and construct real protected services for that session."""

    def __init__(self, database: Path, keys: InstallationKeys) -> None:
        self._database = database
        self._keys = keys
        self._audit = AuditLog(keys.audit)
        self._checkpoint = AuditCheckpoint(
            database.parent / CHECKPOINT_FILENAME, keys.audit, keys.binding
        )
        self._auth = Authentication(database, audit=self._audit.record_authentication)
        self._initialized = False
        self._token: str | None = None
        self._lock = RLock()

    def entry_route(self) -> AccountEntry:
        """Initialize the approved role catalog and determine the entry screen."""
        with self._lock:
            try:
                with sqlite_transaction(self._database) as connection:
                    repo = AccountRepository(connection)
                    policy = AuthorizationRepository(connection)
                    if not self._initialized:
                        policy.initialize_roles(ROLE_GRANTS)
                        policy.reserve_write()
                        binding = repo.state("key_binding")
                        if binding is not None and not hmac.compare_digest(
                            binding, self._keys.binding
                        ):
                            raise PersistenceError(
                                "StudyForge's installation keys do not match this database."
                            )
                        self._seal_audit(connection, repo)
                        if binding is None:
                            for name in repo.encrypted_names():
                                self._keys.check_name(name)
                            repo.set_once("key_binding", self._keys.binding)
                    has_accounts = repo.has_accounts()
                    if has_accounts:
                        repo.set_once("first_administrator_created", "1")
                    elif repo.state("first_administrator_created") is not None:
                        raise PersistenceError("The initialized installation has no accounts.")
            except sqlite3.Error as error:
                raise PersistenceError(
                    "StudyForge could not prepare its account storage."
                ) from error
            self._initialized = True
            return AccountEntry.SIGN_IN if has_accounts else AccountEntry.FIRST_RUN_SETUP

    def create_first_administrator(
        self, *, username: str, display_name: str, password: str
    ) -> None:
        """Provision the first administrator once, without signing in automatically."""
        with self._lock:
            if self.entry_route() is not AccountEntry.FIRST_RUN_SETUP:
                raise ConflictError("First-run setup is already complete.")
            username, encrypted_name, encoded = self._prepare_account(
                username, display_name, password
            )
            try:
                with sqlite_transaction(self._database) as connection:
                    roles = AuthorizationRepository(connection)
                    roles.reserve_write()
                    repo = AccountRepository(connection)
                    if repo.has_accounts() or repo.state("first_administrator_created") is not None:
                        raise ConflictError("First-run setup is already complete.")
                    user_id = repo.create(username, encrypted_name, encoded)
                    roles.assign_roles(user_id, frozenset({"Administrator"}))
                    repo.set_once("first_administrator_created", "1")
                    self._audit.append(
                        connection,
                        action="account.provision",
                        outcome="success",
                        actor_id=None,
                        resource_type="account",
                        resource_id=user_id,
                    )
            except sqlite3.Error as error:
                raise PersistenceError(
                    "StudyForge could not create the first administrator."
                ) from error

    def sign_in(self, *, username: str, password: str) -> None:
        """Verify credentials and retain the opaque session inside the desktop account service."""
        with self._lock:
            if not self._initialized:
                raise PersistenceError("StudyForge account storage is unavailable.")
            if self._token is not None:
                self.sign_out()
            self._token = self._auth.sign_in(username, password)

    def reauthenticate(self, *, password: str) -> None:
        """Verify the active account's password again."""
        self._access().reauthenticate(password)

    def workspace_services(self) -> WorkspaceServices:
        """Construct the seven real service ports for the current session."""
        with self._lock:
            token = self._current_token()
            self._auth.validate_session(token)
            services = AcademicServices(self._access())
            return WorkspaceServices(
                courses=services,
                topics=services,
                assessments=services,
                planner=services,
                preferences=services,
                undo=services,
                dashboard=services,
            )

    def sign_out(self) -> None:
        """Drop the local token and revoke it from SQLite."""
        with self._lock:
            token, self._token = self._token, None
            if token is not None:
                self._auth.sign_out(token)
                try:
                    with sqlite_transaction(self._database) as connection:
                        AuthorizationRepository(connection).reserve_write()
                        self._seal_audit(connection, AccountRepository(connection))
                except sqlite3.Error as error:
                    raise PersistenceError(
                        "StudyForge could not verify its audit checkpoint."
                    ) from error

    def create_account(
        self, *, username: str, display_name: str, password: str, confirmation: str
    ) -> int:
        """Create an account after fresh confirmation of the administrator's password."""
        access = self._access()
        access.reauthenticate(confirmation)

        def create(connection, actor):
            values = self._prepare_account(username, display_name, password)
            try:
                return AccountRepository(connection).create(*values)
            except sqlite3.IntegrityError as error:
                raise ConflictError("That username is already in use.") from error

        return access.run("account.manage", create, write=True, action="account.create")

    def set_account_active(self, user_id: int, active: bool, *, confirmation: str) -> None:
        """Deactivate or reactivate another account without removing the last active admin."""
        access = self._access()
        access.reauthenticate(confirmation)

        def change(connection, actor):
            repo = AccountRepository(connection)
            roles = AuthorizationRepository(connection)
            if type(active) is not bool:
                raise ValidationError("Choose a valid account status.")
            if user_id == actor:
                raise AuthorizationDenied("You cannot change your own account status here.")
            status = repo.active(user_id)
            if status is None:
                raise NotFoundError("This account is unavailable.")
            if (
                status
                and not active
                and "Administrator" in roles.grants(user_id)
                and roles.active_admin_count() == 1
            ):
                raise ConflictError("The last active administrator must remain active.")
            repo.set_active(user_id, active)

        access.run(
            "account.manage",
            change,
            write=True,
            action="account.status",
            audit_target=("account", user_id),
        )

    def reset_password(self, user_id: int, password: str, *, confirmation: str) -> None:
        """Reset another account's password and revoke that account's sessions."""
        access = self._access()
        access.reauthenticate(confirmation)

        def reset(connection, actor):
            repo = AccountRepository(connection)
            if repo.active(user_id) is None:
                raise NotFoundError("This account is unavailable.")
            repo.set_password(user_id, hash_password(password))

        access.run(
            "account.manage",
            reset,
            write=True,
            action="account.password_reset",
            audit_target=("account", user_id),
        )
        if self._token is not None:
            try:
                self._auth.validate_session(self._token)
            except SessionUnavailableError:
                self.sign_out()

    def roles_for(self, user_id: int) -> tuple[str, ...]:
        """Return assigned role labels through the administration permission."""

        def read(connection, actor):
            if AccountRepository(connection).active(user_id) is None:
                raise NotFoundError("This account is unavailable.")
            return tuple(sorted(AuthorizationRepository(connection).grants(user_id)))

        return self._access().run("account.manage", read)

    def assign_roles(self, user_id: int, role_names: set[str], *, confirmation: str) -> None:
        """Replace another account's roles subject to compatibility and last-admin safeguards."""
        access = self._access()
        access.reauthenticate(confirmation)

        def assign(connection, actor):
            if user_id == actor:
                raise AuthorizationDenied("You cannot change your own role assignments.")
            if not compatible_roles(role_names):
                raise ValidationError("Choose a compatible combination of approved roles.")
            roles = AuthorizationRepository(connection)
            active = AccountRepository(connection).active(user_id)
            if active is None:
                raise NotFoundError("This account is unavailable.")
            if (
                active
                and "Administrator" in roles.grants(user_id)
                and "Administrator" not in role_names
            ):
                if roles.active_admin_count() == 1:
                    raise ConflictError("The last active administrator must keep that role.")
            roles.assign_roles(user_id, role_names)

        access.run(
            "role.assign",
            assign,
            write=True,
            action="role.assign",
            audit_target=("account", user_id),
        )

    def assign_adviser(self, adviser_id: int, learner_id: int, *, confirmation: str) -> None:
        """Assign an active adviser to a distinct active learner."""
        access = self._access()
        access.reauthenticate(confirmation)

        def assign(connection, actor):
            repo = AccountRepository(connection)
            roles = AuthorizationRepository(connection)
            if (
                adviser_id == learner_id
                or not repo.active(adviser_id)
                or not repo.active(learner_id)
            ):
                raise ValidationError("Choose a distinct active adviser and learner.")
            if "Academic Adviser" not in roles.grants(adviser_id):
                raise ValidationError("The assigned account must hold the Academic Adviser role.")
            if not {"Student", "Administrator"} & roles.grants(learner_id).keys():
                raise ValidationError("The learner must have access to their own academic records.")
            roles.assign_adviser(adviser_id, learner_id)

        access.run(
            "role.assign",
            assign,
            write=True,
            action="adviser.assign",
            audit_target=("account", learner_id),
        )

    def audit_entries(self) -> tuple[AuditEntry, ...]:
        """Read audit entries through the read-only auditor permission."""
        return self._access().run("audit.read", lambda c, _: tuple(AuditRepository(c).in_order()))

    def verify_audit(self) -> bool:
        """Check audit integrity through the read-only auditor permission."""

        def verify(connection, actor):
            self._checkpoint.verify(connection, required=True)
            return self._audit.verify_chain(connection)

        return self._access().run("audit.read", verify)

    def _seal_audit(self, connection: sqlite3.Connection, repo: AccountRepository) -> None:
        self._checkpoint.verify(connection, required=repo.state("audit_checkpoint") is not None)
        if not self._audit.verify_chain(connection):
            raise PersistenceError("The audit chain could not be verified.")
        self._checkpoint.seal(connection)
        repo.set_once("audit_checkpoint", "1")

    def _current_token(self) -> str:
        if self._token is None:
            raise SessionUnavailableError("Please sign in again.")
        return self._token

    def _access(self) -> ProtectedOperations:
        return ProtectedOperations(self._database, self._current_token(), self._auth, self._audit)

    def _prepare_account(self, username: str, name: str, password: str) -> tuple[str, str, str]:
        username = username.strip()
        if not _USERNAME.fullmatch(username):
            raise ValidationError(
                "Use a username of 3 to 64 letters, digits, dots, dashes, or underscores."
            )
        name = name.strip()
        if not 1 <= len(name) <= 100:
            raise ValidationError("Enter a display name between 1 and 100 characters.")
        return username, self._keys.protect_name(name), hash_password(password)


def build_accounts(database: Path) -> DesktopAccounts:
    """Prepare installation keys before SQLite initialization and supply real desktop accounts."""
    return ProductionAccounts(database, load_installation_keys(database))
