"""Concrete desktop accounts, first-run setup, registration, and protected administration."""

import hmac
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from time import time

from data.account_repository import AccountRepository, StoredAccount
from data.audit_repository import AuditRepository
from data.authorization_repository import AuthorizationRepository
from data.sqlite_connection import sqlite_transaction
from security.audit import AuditLog
from security.audit_checkpoint import CHECKPOINT_FILENAME, AuditCheckpoint
from security.authentication import Authentication, SessionUnavailableError, hash_password
from security.authorization import ROLE_GRANTS, AuthorizationDenied, compatible_roles
from security.keys import InstallationKeys, load_installation_keys
from security.profile_picture import validate_profile_picture
from security.protected_operations import ProtectedOperations
from security.recovery import create_archive
from services.account_port import (
    AccountEntry,
    AccountView,
    AuditEventView,
    AuditFailure,
    AuditVerification,
    AuditVerificationStatus,
    DesktopAccounts,
    RegistrationRateLimitedError,
    RegistrationUnavailableError,
    StudentRegistration,
    WorkspaceServices,
)
from services.ai_learning import ProductionAIStudy
from services.application_errors import (
    ApplicationError,
    ConflictError,
    NotFoundError,
    PersistenceError,
    ValidationError,
)
from services.production_academic import AcademicServices

_USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{2,63}")
_REGISTRATION_LIMIT = 5
_REGISTRATION_WINDOW = 60
_REGISTRATION_ACTION = "account.register_student"
_REGISTRATION_UNAVAILABLE = "Student registration is unavailable. Contact your administrator."


class ProductionAccounts:
    """Own a desktop session and construct real protected services for that session."""

    def __init__(self, database: Path, keys: InstallationKeys) -> None:
        """Bind identity, session, and audit services to one installation."""
        self._database = database
        self._keys = keys
        self._audit = AuditLog(keys.audit)
        self._checkpoint = AuditCheckpoint(
            database.parent / CHECKPOINT_FILENAME, keys.audit, keys.binding
        )
        self._auth = Authentication(database, audit=self._record_authentication)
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
                        self._migrate_confidential_names(connection, repo)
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

    def student_registration_available(self) -> bool:
        """Read the installation policy for account screens."""
        if not self._initialized:
            return False
        try:
            with sqlite_transaction(self._database) as connection:
                return AccountRepository(connection).student_registration_enabled()
        except sqlite3.Error:
            raise PersistenceError("StudyForge could not read the registration setting.") from None

    def set_student_registration(self, enabled: bool, *, confirmation: str) -> None:
        """Require fresh credentials and the existing account administration permission."""
        access = self._access()
        access.reauthenticate(confirmation)

        def update(connection: sqlite3.Connection, actor: int) -> None:
            """Validate the policy value and write it inside the protected update."""
            if not isinstance(enabled, bool):
                raise ValidationError("Choose whether to allow Student registration.")
            AccountRepository(connection).set_student_registration(enabled)

        action = "account.registration.policy"
        if isinstance(enabled, bool):
            action += ".enable" if enabled else ".disable"
        access.run("account:manage", update, write=True, action=action)

    def register_student(self, request: StudentRegistration) -> None:
        """Provision a Student account and audit the outcome without issuing a session."""
        with self._lock:
            if not self._initialized:
                raise RegistrationUnavailableError(_REGISTRATION_UNAVAILABLE)
            valid_request = type(request) is StudentRegistration
            action = _REGISTRATION_ACTION if valid_request else f"{_REGISTRATION_ACTION}.invalid"
            try:
                with self._registration_write() as connection:
                    repo = self._require_student_registration(connection)
                    if not repo.consume_student_registration_attempt(
                        int(time()), _REGISTRATION_LIMIT, _REGISTRATION_WINDOW
                    ):
                        raise RegistrationRateLimitedError(
                            "Too many registration attempts. Wait a minute and try again."
                        )
                if not valid_request:
                    raise ValidationError("Enter only a username, display name and password.")
                values = self._prepare_account(
                    request.username, request.display_name, request.password
                )
                with self._registration_write() as connection:
                    repo = self._require_student_registration(connection)
                    try:
                        user_id = repo.create(*values)
                    except sqlite3.IntegrityError as error:
                        if (
                            getattr(error, "sqlite_errorcode", None)
                            != sqlite3.SQLITE_CONSTRAINT_UNIQUE
                        ):
                            raise
                        raise ConflictError(
                            "Choose a different username or contact your administrator."
                        ) from None
                    AuthorizationRepository(connection).assign_roles(
                        user_id, frozenset({"Student"})
                    )
                    self._audit.append(
                        connection,
                        action=action,
                        outcome="success",
                        actor_id=None,
                        resource_type="account",
                        resource_id=user_id,
                    )
            except ApplicationError as error:
                denied = not valid_request or isinstance(
                    error, (RegistrationUnavailableError, RegistrationRateLimitedError)
                )
                with self._registration_write() as connection:
                    self._audit.append(
                        connection,
                        action=action,
                        outcome="denied" if denied else "failure",
                        actor_id=None,
                    )
                raise

    def _require_student_registration(self, connection: sqlite3.Connection) -> AccountRepository:
        """Require the current registration policy and a signed-out account flow."""
        repo = AccountRepository(connection)
        if not repo.student_registration_enabled():
            raise RegistrationUnavailableError(_REGISTRATION_UNAVAILABLE)
        if self._token is not None:
            try:
                self._auth.account_in_transaction(connection, self._token)
            except SessionUnavailableError:
                self._token = None
            else:
                raise RegistrationUnavailableError("Sign out before creating a Student account.")
        return repo

    @contextmanager
    def _registration_write(self) -> Iterator[sqlite3.Connection]:
        """Reserve the SQLite writer and verify the audit checkpoint before registration writes."""
        try:
            with sqlite_transaction(self._database) as connection:
                AuthorizationRepository(connection).reserve_write()
                self._checkpoint.verify(connection, required=True)
                yield connection
        except sqlite3.Error:
            raise PersistenceError("StudyForge could not complete Student registration.") from None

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
        """Construct the real service ports for the current session."""
        with self._lock:
            token = self._current_token()
            self._auth.validate_session(token)
            access = self._access()
            services = AcademicServices(access)
            return WorkspaceServices(
                courses=services,
                topics=services,
                assessments=services,
                planner=services,
                preferences=services,
                undo=services,
                dashboard=services,
                ai=ProductionAIStudy(access, self._keys),
            )

    def current_permissions(self) -> frozenset[str]:
        """Read navigation hints from the same rules applied to service calls."""
        return self._access().current_permissions()

    def profile_picture(self) -> bytes | None:
        """Read the current account's picture after resolving its live session."""

        def read(connection: sqlite3.Connection, actor: int) -> bytes | None:
            stored = AccountRepository(connection).profile_picture(actor)
            return self._keys.reveal_profile_picture(actor, stored) if stored is not None else None

        return self._access().run_own_account(read, action="account.profile_picture_read")

    def set_profile_picture(self, picture: bytes) -> None:
        """Validate and encrypt the current account's new picture."""

        def save(connection: sqlite3.Connection, actor: int) -> None:
            validate_profile_picture(picture)
            protected = self._keys.protect_profile_picture(actor, picture)
            AccountRepository(connection).set_profile_picture(actor, protected)

        self._access().run_own_account(save, action="account.profile_picture_set", write=True)

    def remove_profile_picture(self) -> None:
        """Remove the picture owned by the current session."""
        self._access().run_own_account(
            lambda connection, actor: AccountRepository(connection).remove_profile_picture(actor),
            action="account.profile_picture_remove",
            write=True,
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
            """Validate and insert the account inside the authorized transaction."""
            values = self._prepare_account(username, display_name, password)
            try:
                return AccountRepository(connection).create(*values)
            except sqlite3.IntegrityError as error:
                raise ConflictError("That username is already in use.") from error

        return access.run("account:manage", create, write=True, action="account.create")

    def list_accounts(self, search: str = "") -> list[AccountView]:
        """List accounts matching a login name after checking administrator access."""

        def read(connection, actor):
            """Filter installed accounts and return their masked projections."""
            if not isinstance(search, str):
                raise ValidationError("Enter a username to search.")
            query = search.strip().casefold()
            return [
                self._account_view(connection, row)
                for row in AccountRepository(connection).list_accounts()
                if query in row.username.casefold()
            ]

        return self._access().run("account:manage", read)

    def get_account(self, user_id: int) -> AccountView:
        """Read masked details for one authorized target account."""
        return self._access().run(
            "account:manage", lambda connection, actor: self._read_account(connection, user_id)
        )

    def reveal_account_name(self, user_id: int, *, confirmation: str) -> str:
        """Reauthenticate and audit a deliberate reveal of the confidential field."""
        access = self._access()
        access.reauthenticate(confirmation)

        def reveal(connection, actor):
            """Read and decrypt the authorized account's confidential display name."""
            row = AccountRepository(connection).get_account(user_id)
            if row is None:
                raise NotFoundError("This account is unavailable.")
            return self._keys.reveal_name(row.stored_name)

        return access.run(
            "account:manage",
            reveal,
            write=True,
            action="account.name.reveal",
            audit_target=("account", user_id),
        )

    def update_account(self, user_id: int, *, display_name: str, confirmation: str) -> AccountView:
        """Edit the encrypted display name after fresh administrator confirmation."""
        access = self._access()
        access.reauthenticate(confirmation)

        def update(connection, actor):
            """Store the validated encrypted name and return the masked projection."""
            repo = AccountRepository(connection)
            if repo.get_account(user_id) is None:
                raise NotFoundError("This account is unavailable.")
            repo.set_display_name(
                user_id, self._keys.protect_name(self._validated_name(display_name))
            )
            return self._read_account(connection, user_id)

        return access.run(
            "account:manage",
            update,
            write=True,
            action="account.update",
            audit_target=("account", user_id),
        )

    def _read_account(self, connection: sqlite3.Connection, user_id: int) -> AccountView:
        """Return one masked account, or report that the target is unavailable."""
        row = AccountRepository(connection).get_account(user_id)
        if row is None:
            raise NotFoundError("This account is unavailable.")
        return self._account_view(connection, row)

    def _account_view(self, connection: sqlite3.Connection, row: StoredAccount) -> AccountView:
        """Project a stored account to masked details with its assigned role labels."""
        roles = tuple(sorted(AuthorizationRepository(connection).grants(row.user_id)))
        return AccountView(row.user_id, row.username, "••••", row.is_active, roles)

    def set_account_active(self, user_id: int, active: bool, *, confirmation: str) -> None:
        """Deactivate or reactivate another account without removing the last active admin."""
        access = self._access()
        access.reauthenticate(confirmation)

        def change(connection, actor):
            """Apply a valid status change after checking administrator safeguards."""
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
            "account:manage",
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
            """Validate and replace the password hash for the authorized account."""
            repo = AccountRepository(connection)
            if repo.active(user_id) is None:
                raise NotFoundError("This account is unavailable.")
            repo.set_password(user_id, hash_password(password))

        access.run(
            "account:manage",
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
            """Read installed role names for the target account."""
            if AccountRepository(connection).active(user_id) is None:
                raise NotFoundError("This account is unavailable.")
            return tuple(sorted(AuthorizationRepository(connection).grants(user_id)))

        return self._access().run("account:manage", read)

    def assign_roles(self, user_id: int, role_names: set[str], *, confirmation: str) -> None:
        """Replace another account's roles subject to compatibility and last-admin safeguards."""
        access = self._access()
        access.reauthenticate(confirmation)

        def assign(connection, actor):
            """Check the role combination, update assignments, and revoke stale sessions."""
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
            current = roles.grants(user_id).keys()
            if current != role_names:
                roles.assign_roles(user_id, role_names)
                if current - role_names:
                    roles.revoke_sessions(user_id)

        access.run(
            "role:assign",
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
            """Validate both roles and assign an eligible adviser to a learner."""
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
            "role:assign",
            assign,
            write=True,
            action="adviser.assign",
            audit_target=("account", learner_id),
        )

    def unassign_adviser(self, adviser_id: int, learner_id: int, *, confirmation: str) -> None:
        """Remove an adviser assignment after confirming the current administrator."""
        access = self._access()
        access.reauthenticate(confirmation)

        def unassign(connection, actor):
            """Remove an existing adviser assignment through the authorized transaction."""
            if not AuthorizationRepository(connection).unassign_adviser(adviser_id, learner_id):
                raise NotFoundError("This adviser assignment is unavailable.")

        access.run(
            "role:assign",
            unassign,
            write=True,
            action="adviser.unassign",
            audit_target=("account", learner_id),
        )

    def audit_entries(self) -> tuple[AuditEventView, ...]:
        """Read audit entries through the read-only auditor permission."""
        return self._access().run(
            "audit:read",
            lambda c, _: tuple(
                AuditEventView(
                    row.event_id,
                    row.occurred_at,
                    row.actor_id,
                    row.action,
                    row.outcome,
                    row.resource_type,
                    row.resource_id,
                )
                for row in AuditRepository(c).in_order()
            ),
        )

    def verify_audit(self) -> bool:
        """Check audit integrity through the read-only auditor permission."""

        def verify(connection, actor):
            """Validate the existing checkpoint and verify the HMAC chain."""
            self._checkpoint.verify(connection, required=True)
            return self._audit.verify_chain(connection)

        return self._access().run("audit:read", verify)

    def verify_audit_detailed(self) -> AuditVerification:
        """Return audit integrity details through the existing read-only permission."""

        def verify(connection: sqlite3.Connection, _actor: int) -> AuditVerification:
            failure = self._checkpoint.find_failure(connection, required=True)
            if failure is not None and failure.reason in (
                AuditFailure.CHECKPOINT_INTEGRITY_FAILURE,
                AuditFailure.VERIFICATION_UNAVAILABLE,
            ):
                return AuditVerification(
                    status=(
                        AuditVerificationStatus.UNAVAILABLE
                        if failure.reason is AuditFailure.VERIFICATION_UNAVAILABLE
                        else AuditVerificationStatus.INVALID
                    ),
                    reason=failure.reason,
                    verified_entries=0,
                )
            chain = self._audit.verify_chain_detailed(connection)
            if failure is None or chain.first_invalid_entry_id is not None:
                return chain
            missing_entry_id = None
            if (
                chain.status is AuditVerificationStatus.VERIFIED
                and failure.missing_anchor_id is not None
                and chain.verified_entries < failure.missing_anchor_id
            ):
                # The scan proved a contiguous prefix and the seal proved a later entry existed.
                missing_entry_id = chain.verified_entries + 1
            return AuditVerification(
                status=AuditVerificationStatus.INVALID,
                first_invalid_entry_id=missing_entry_id,
                reason=failure.reason,
                verified_entries=chain.verified_entries,
            )

        return self._access().run("audit:read", verify)

    def _seal_audit(self, connection: sqlite3.Connection, repo: AccountRepository) -> None:
        """Verify the audit history before recording its checkpoint."""
        self._checkpoint.verify(connection, required=repo.state("audit_checkpoint") is not None)
        if not self._audit.verify_chain(connection):
            raise PersistenceError("The audit chain could not be verified.")
        self._checkpoint.seal(connection)
        repo.set_once("audit_checkpoint", "1")

    def create_backup(self, destination: Path, *, confirmation: str) -> Path:
        """Authorize export before copying a consistent read snapshot."""
        access = self._access()
        access.reauthenticate(confirmation)
        access.run(
            "account:manage", lambda connection, actor: None, write=True, action="backup.request"
        )

        def backup(connection, actor):
            """Verify the checkpoint and export the authorized SQLite snapshot."""
            self._checkpoint.verify(connection, required=True)
            return create_archive(connection, destination, self._keys)

        return access.run("account:manage", backup, action="backup.export")

    def _current_token(self) -> str:
        """Return the retained session token, or require sign-in."""
        if self._token is None:
            raise SessionUnavailableError("Please sign in again.")
        return self._token

    def _access(self) -> ProtectedOperations:
        """Build a protected operation boundary for the retained session."""
        return ProtectedOperations(
            self._database, self._current_token(), self._auth, self._audit, self._checkpoint
        )

    def _record_authentication(
        self, connection: sqlite3.Connection, action: str, outcome: str, actor_id: int | None
    ) -> None:
        """Verify the checkpoint before appending an authentication event."""
        self._checkpoint.verify(connection, required=True)
        self._audit.record_authentication(connection, action, outcome, actor_id)

    def _prepare_account(self, username: str, name: str, password: str) -> tuple[str, str, str]:
        """Validate the supplied profile, encrypt its name, and hash its password."""
        username = username.strip() if isinstance(username, str) else ""
        if not _USERNAME.fullmatch(username):
            raise ValidationError(
                "Use a username of 3 to 64 letters, digits, dots, dashes, or underscores."
            )
        return (
            username,
            self._keys.protect_name(self._validated_name(name)),
            hash_password(password),
        )

    @staticmethod
    def _validated_name(name: str) -> str:
        """Normalize a nonempty display name and reject invalid characters."""
        name = name.strip() if isinstance(name, str) else ""
        if not 1 <= len(name) <= 100 or not name.isprintable():
            raise ValidationError("Enter a display name of 1 to 100 printable characters.")
        return name

    def _migrate_confidential_names(
        self, connection: sqlite3.Connection, repo: AccountRepository
    ) -> None:
        """Encrypt legacy names and append one audit event for each migrated account."""
        names = repo.legacy_names()
        if names:
            repo.scrub_replaced_names()
        for user_id, name in names:
            if not isinstance(name, str):
                raise PersistenceError("The stored account name could not be protected.")
            repo.set_display_name(user_id, self._keys.protect_name(name))
            self._audit.append(
                connection,
                action="account.encrypt_legacy_name",
                outcome="success",
                actor_id=None,
                resource_type="account",
                resource_id=user_id,
            )


def build_accounts(database: Path) -> DesktopAccounts:
    """Prepare installation keys before SQLite initialization and supply real desktop accounts."""
    return ProductionAccounts(database, load_installation_keys(database))
