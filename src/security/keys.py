"""Load or initialize installation audit and field encryption keys."""

import base64
import binascii
import hmac
import json
import os
import secrets
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from data.account_repository import existing_key_binding
from services.application_errors import PersistenceError

AUDIT_KEY_ENV = "STUDYFORGE_AUDIT_KEY"
FIELD_KEY_ENV = "STUDYFORGE_FIELD_KEY"
KEY_FILENAME = ".studyforge-keys.json"
_KEY_ERROR = "StudyForge's installation keys are missing or invalid."
_PROFILE_PICTURE_CONTEXT = b"StudyForge profile picture v1\0"


@dataclass(frozen=True)
class InstallationKeys:
    """Two independent keys scoped to the application data directory."""

    audit: bytes = field(repr=False)
    field_key: bytes = field(repr=False)

    @property
    def binding(self) -> str:
        """Derive a verification value for this pair of installation keys."""
        return hmac.digest(
            self.audit, b"StudyForge key binding v1\0" + self.field_key, "sha256"
        ).hex()

    def protect_name(self, display_name: str) -> str:
        """Encrypt a display name for storage."""
        return self.protect_text(display_name)

    def protect_text(self, value: str) -> str:
        """Apply the installation's existing field protection to stored text."""
        return "fernet:" + Fernet(self.field_key).encrypt(value.encode()).decode("ascii")

    def check_name(self, stored: str) -> None:
        """Verify a legacy encrypted value before binding an existing database."""
        self.reveal_name(stored)

    def reveal_name(self, stored: str) -> str:
        """Decrypt a display name after the service has authorized its disclosure."""
        try:
            return self.reveal_text(stored)
        except PersistenceError as error:
            raise PersistenceError("The stored account name could not be decrypted.") from error

    def reveal_text(self, stored: str) -> str:
        """Read protected text after the service has scoped access."""
        if not isinstance(stored, str) or not stored.startswith("fernet:"):
            raise PersistenceError("The stored protected text could not be read.")
        try:
            return (
                Fernet(self.field_key)
                .decrypt(stored.removeprefix("fernet:").encode("ascii"))
                .decode()
            )
        except (InvalidToken, UnicodeError) as error:
            raise PersistenceError("The stored protected text could not be read.") from error

    def protect_profile_picture(self, user_id: int, picture: bytes) -> bytes:
        """Encrypt a picture and authenticate its account association."""
        scope = _PROFILE_PICTURE_CONTEXT + user_id.to_bytes(8, "big")
        return Fernet(self.field_key).encrypt(scope + picture)

    def reveal_profile_picture(self, user_id: int, stored: bytes) -> bytes:
        """Decrypt the picture after its account has been authorized."""
        scope = _PROFILE_PICTURE_CONTEXT + user_id.to_bytes(8, "big")
        try:
            data = Fernet(self.field_key).decrypt(stored)
        except (InvalidToken, TypeError) as error:
            raise PersistenceError("The saved profile picture could not be read.") from error
        if not data.startswith(scope):
            raise PersistenceError("The saved profile picture could not be read.")
        return data[len(scope) :]


def _parse_keys(audit: str, field_key: str) -> InstallationKeys:
    """Validate distinct installation keys and return their binary representations."""
    raw_audit = base64.b64decode(audit, altchars=b"-_", validate=True)
    raw_field = base64.b64decode(field_key, altchars=b"-_", validate=True)
    if len(raw_audit) != 32 or len(raw_field) != 32 or raw_audit == raw_field:
        raise ValueError("Invalid installation key sizes or key reuse")
    return InstallationKeys(raw_audit, base64.urlsafe_b64encode(raw_field))


def load_installation_keys(database: Path) -> InstallationKeys:
    """Load environment keys first, or create a private file only on a fresh installation."""
    from_audit = os.environ.get(AUDIT_KEY_ENV)
    from_field = os.environ.get(FIELD_KEY_ENV)
    key_path = database.parent / KEY_FILENAME
    try:
        if from_audit is not None or from_field is not None:
            if not from_audit or not from_field:
                raise PersistenceError(_KEY_ERROR)
            keys = _parse_keys(from_audit, from_field)
        else:
            keys = _load_local_keys(database, key_path)

        if database.exists():
            binding = existing_key_binding(database)
            if binding is not None and not hmac.compare_digest(binding, keys.binding):
                raise PersistenceError(_KEY_ERROR)
        return keys
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, binascii.Error) as error:
        raise PersistenceError(_KEY_ERROR) from error


def _load_local_keys(database: Path, key_path: Path) -> InstallationKeys:
    """Read the existing key file or create one for an eligible fresh installation."""
    if key_path.is_symlink() or key_path.exists():
        return _read_key_file(key_path)
    if database.exists():
        raise PersistenceError(_KEY_ERROR)
    if any((parent / ".git").exists() for parent in (key_path.parent, *key_path.parents)):
        raise PersistenceError(
            "Choose an application data directory outside the source repository."
        )

    key_path.parent.mkdir(parents=True, exist_ok=True)
    keys = InstallationKeys(secrets.token_bytes(32), Fernet.generate_key())
    try:
        descriptor = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return _load_local_keys(database, key_path)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "audit": base64.urlsafe_b64encode(keys.audit).decode("ascii"),
                "field": keys.field_key.decode("ascii"),
            },
            handle,
        )
        handle.flush()
        os.fsync(handle.fileno())
    return keys


def _read_key_file(path: Path) -> InstallationKeys:
    """Load and validate the local installation key file."""
    if path.is_symlink() or not path.is_file():
        raise PersistenceError(_KEY_ERROR)
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise PersistenceError("The StudyForge key file must be private to the application user.")
    stored = json.loads(path.read_text(encoding="utf-8"))
    return _parse_keys(stored["audit"], stored["field"])


def load_recovery_keys(key_file: Path | None = None) -> InstallationKeys:
    """Read the original installation keys without creating replacements."""
    try:
        if key_file is not None:
            return _read_key_file(key_file)
        return _parse_keys(os.environ[AUDIT_KEY_ENV], os.environ[FIELD_KEY_ENV])
    except (OSError, UnicodeError, ValueError, TypeError, KeyError) as error:
        raise PersistenceError(_KEY_ERROR) from error
