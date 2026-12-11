"""Password and session controls used by the StudyForge desktop account service."""

import re
import secrets
import sqlite3
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from time import time
from unicodedata import normalize

from argon2 import PasswordHasher
from argon2.exceptions import HashingError, InvalidHashError, VerificationError

from data.authentication_repository import AccountCredentials, AuthenticationRepository
from data.sqlite_connection import sqlite_transaction
from services.application_errors import ApplicationError, PersistenceError, ValidationError

_MAX_PASSWORD_BYTES = 1024
_MAX_FAILURES = 5
_ATTEMPT_WINDOW_SECONDS = 15 * 60
_SESSION_SECONDS = 30 * 60
_UNKNOWN_ACCOUNT = 0
_SESSION_TOKEN = re.compile(r"[a-zA-Z0-9_-]{43}")
_COMMON_PASSWORDS = frozenset(
    {
        "123456789012",
        "123456789012345",
        "password1234",
        "password12345",
        "passwordpassword",
        "qwertyuiop123",
        "qwerty123456",
        "qwertyuiopasdf",
        "administrator",
        "administrator123",
        "letmein12345",
        "iloveyou1234",
        "welcome12345",
        "111111111111",
        "000000000000",
        "studyforge123",
        "studyforge1234",
        "changeme1234",
        "123456789abc",
    }
)

type AuditAuthentication = Callable[[sqlite3.Connection, str, str, int | None], None]


class SignInError(ApplicationError):
    """Generic credential or rate-limit failure suitable for display."""


class SessionUnavailableError(ApplicationError):
    """The current desktop session cannot be used."""


def _usable_password(password: str) -> bool:
    """Check the type and UTF-8 size before processing a password."""
    if not isinstance(password, str) or not 1 <= len(password) <= _MAX_PASSWORD_BYTES:
        return False
    try:
        return len(password.encode("utf-8")) <= _MAX_PASSWORD_BYTES
    except UnicodeEncodeError:
        return False


def hash_password(password: str) -> str:
    """Validate a new password and return an Argon2id hash for storage."""
    if not _usable_password(password) or len(password) < 12:
        raise ValidationError("Use at least 12 characters and at most 1024 UTF-8 bytes.")
    if normalize("NFKC", password).strip().casefold() in _COMMON_PASSWORDS:
        raise ValidationError("Choose a less common password.")
    try:
        return PasswordHasher().hash(password)
    except HashingError as error:
        raise PersistenceError("The password could not be processed.") from error


def _session_digest(token: str) -> bytes:
    """Validate the opaque token format and derive its lookup digest."""
    if not isinstance(token, str) or _SESSION_TOKEN.fullmatch(token) is None:
        raise SessionUnavailableError("Please sign in again.")
    return sha256(token.encode("ascii")).digest()


class Authentication:
    """Authenticate accounts and issue expiring opaque sessions.

    The account service keeps raw session tokens in its own process. Auth events
    require an audit writer that uses the same SQLite transaction.
    """

    def __init__(
        self, database: Path, *, audit: AuditAuthentication, clock: Callable[[], float] = time
    ) -> None:
        """Set up password verification, session storage, and audited timing."""
        self._database = database
        self._audit = audit
        self._clock = clock
        self._hasher = PasswordHasher()
        self._dummy_secret = secrets.token_urlsafe(32)
        try:
            self._dummy_hash = self._hasher.hash(self._dummy_secret)
        except HashingError as error:
            raise PersistenceError("Sign-in is temporarily unavailable.") from error

    def sign_in(self, username: str, password: str) -> str:
        """Verify credentials and return a new opaque session token to the account service."""
        now = int(self._clock())
        token = None
        try:
            with sqlite_transaction(self._database) as connection:
                repo = AuthenticationRepository(connection)
                account = (
                    repo.credentials_for_username(username.strip())
                    if (isinstance(username, str) and len(username) <= 256)
                    else None
                )
                verified = self._check_attempt(repo, account, password, now)
                user_id = account.user_id if account is not None else None
                if verified and account is not None:
                    token = secrets.token_urlsafe(32)
                    repo.add_session(
                        _session_digest(token), account.user_id, now + _SESSION_SECONDS, now
                    )
                self._audit(connection, "sign_in", "success" if token else "denied", user_id)
        except sqlite3.Error as error:
            raise PersistenceError("Sign-in is temporarily unavailable.") from error
        if token is None:
            raise SignInError("Could not sign in. Check your details or try again later.")
        return token

    def validate_session(self, token: str) -> int:
        """Resolve a current session to its active account ID for a protected operation."""
        try:
            with sqlite_transaction(self._database) as connection:
                return self.account_in_transaction(connection, token)
        except sqlite3.Error as error:
            raise PersistenceError("The account session could not be checked.") from error

    def account_in_transaction(self, connection: sqlite3.Connection, token: str) -> int:
        """Resolve an active session within the transaction that uses its permissions."""
        account = AuthenticationRepository(connection).session_credentials(
            _session_digest(token), int(self._clock())
        )
        if account is None:
            raise SessionUnavailableError("Please sign in again.")
        return account.user_id

    def reauthenticate(self, token: str, password: str) -> None:
        """Verify the current account's password again before a sensitive operation."""
        digest = _session_digest(token)
        now = int(self._clock())
        try:
            with sqlite_transaction(self._database) as connection:
                repo = AuthenticationRepository(connection)
                account = repo.session_credentials(digest, now)
                verified = self._check_attempt(repo, account, password, now)
                self._audit(
                    connection,
                    "reauthenticate",
                    "success" if verified else "denied",
                    account.user_id if account is not None else None,
                )
        except sqlite3.Error as error:
            raise PersistenceError("The account session could not be checked.") from error
        if account is None:
            raise SessionUnavailableError("Please sign in again.")
        if not verified:
            raise SignInError("Could not confirm your password. Try again later.")

    def sign_out(self, token: str) -> None:
        """Revoke the session and report an audit failure after saving the revocation."""
        digest = _session_digest(token)
        audit_error: Exception | None = None
        try:
            with sqlite_transaction(self._database) as connection:
                user_id = AuthenticationRepository(connection).remove_session(digest)
                if user_id is not None:
                    try:
                        self._audit(connection, "sign_out", "success", user_id)
                    except (ApplicationError, sqlite3.Error) as error:
                        audit_error = error
        except sqlite3.Error as error:
            raise PersistenceError("The account session could not be closed.") from error
        if audit_error is not None:
            raise PersistenceError(
                "Signed out, but the audit entry could not be saved."
            ) from audit_error

    def _check_attempt(
        self,
        repo: AuthenticationRepository,
        account: AccountCredentials | None,
        password: str,
        now: int,
    ) -> bool:
        """Apply the attempt budget and verify credentials for an active account."""
        bucket = account.user_id if account is not None else _UNKNOWN_ACCOUNT
        failures, reset_at = repo.attempts(bucket, now) or (0, now + _ATTEMPT_WINDOW_SECONDS)
        if failures >= _MAX_FAILURES:
            return False

        usable = _usable_password(password)
        encoded = account.password_hash if account is not None and usable else self._dummy_hash
        try:
            matches = self._hasher.verify(encoded, password if usable else self._dummy_secret)
        except (VerificationError, InvalidHashError):
            matches = False
        if account is not None and account.is_active and usable and matches:
            repo.clear_attempts(bucket)
            return True

        failures += 1
        if failures == _MAX_FAILURES:
            reset_at = now + _ATTEMPT_WINDOW_SECONDS
        repo.record_attempts(bucket, failures, reset_at)
        return False
