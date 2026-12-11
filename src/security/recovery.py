"""Create and validate installation-bound backup archives."""

import hashlib
import hmac
import json
import os
import shutil
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from data.account_repository import AccountRepository
from data.recovery_repository import copy_database, revoke_restored_sessions, validate_database
from data.sqlite_connection import sqlite_transaction
from security.audit import AuditLog
from security.audit_checkpoint import CHECKPOINT_FILENAME, AuditCheckpoint
from security.keys import InstallationKeys
from services.application_errors import PersistenceError

DATABASE_FILENAME = "studyforge.db"
_MANIFEST_FILENAME = "manifest.json"
_INVALID = "StudyForge could not validate this backup with the supplied installation keys."


def create_archive(
    connection: sqlite3.Connection, destination: Path, keys: InstallationKeys
) -> Path:
    """Write an authorized read snapshot to a new authenticated archive."""
    destination = _external_path(destination)
    try:
        with TemporaryDirectory(prefix="studyforge-backup-") as directory:
            snapshot = Path(directory) / DATABASE_FILENAME
            copy_database(connection, snapshot)
            with sqlite_transaction(snapshot) as copy:
                _validate_installation(copy, keys)
            metadata = _metadata(snapshot, keys)
            with ZipFile(Path(directory) / "archive.zip", "w", compression=ZIP_DEFLATED) as archive:
                archive.write(snapshot, DATABASE_FILENAME)
                archive.writestr(
                    _MANIFEST_FILENAME, _encode({**metadata, "mac": _sign(metadata, keys)})
                )
            _publish_file(Path(directory) / "archive.zip", destination)
    except FileExistsError as error:
        raise PersistenceError("Choose a backup file that does not already exist.") from error
    except (OSError, sqlite3.Error, BadZipFile) as error:
        raise PersistenceError("StudyForge could not create the backup archive.") from error
    return destination


def restore_archive(archive: Path, destination: Path, keys: InstallationKeys) -> Path:
    """Verify a backup and publish a recovered installation in a new directory."""
    destination = _external_path(destination)
    try:
        with TemporaryDirectory(prefix="studyforge-restore-") as directory:
            scratch = Path(directory)
            snapshot = scratch / DATABASE_FILENAME
            _extract_verified(archive, snapshot, keys)
            checkpoint = scratch / CHECKPOINT_FILENAME
            with sqlite_transaction(snapshot) as connection:
                _validate_installation(connection, keys)
                revoke_restored_sessions(connection)
                AuditLog(keys.audit).append(
                    connection, action="backup.restore", outcome="success", actor_id=None
                )
                AccountRepository(connection).set_once("audit_checkpoint", "1")
                AuditCheckpoint(checkpoint, keys.audit, keys.binding).seal(connection)

            destination.mkdir(mode=0o700)
            try:
                for source in (snapshot, checkpoint):
                    _publish_file(source, destination / source.name)
            except OSError:
                for name in (DATABASE_FILENAME, CHECKPOINT_FILENAME):
                    (destination / name).unlink(missing_ok=True)
                destination.rmdir()
                raise
    except FileExistsError as error:
        raise PersistenceError("Choose a new directory for the restored installation.") from error
    except (
        OSError,
        sqlite3.Error,
        BadZipFile,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
    ) as error:
        raise PersistenceError(_INVALID) from error
    return destination / DATABASE_FILENAME


def _external_path(path: Path) -> Path:
    """Resolve a backup or restore location and reject repository paths."""
    resolved = path.parent.resolve() / path.name
    if any((parent / ".git").exists() for parent in (resolved, *resolved.parents)):
        raise PersistenceError("Choose a location outside the source repository.")
    return resolved


def _validate_installation(connection: sqlite3.Connection, keys: InstallationKeys) -> None:
    """Verify the recovery key binding, database integrity, and audit history."""
    validate_database(connection)
    accounts = AccountRepository(connection)
    binding = accounts.state("key_binding")
    if binding is None or not hmac.compare_digest(binding, keys.binding):
        raise PersistenceError(_INVALID)
    if not AuditLog(keys.audit).verify_chain(connection):
        raise PersistenceError("The backup audit chain could not be verified.")
    if accounts.legacy_names():
        raise PersistenceError("The backup contains an unprotected account name.")
    for stored_name in accounts.encrypted_names():
        keys.check_name(stored_name)


def _metadata(snapshot: Path, keys: InstallationKeys) -> dict[str, int | str]:
    """Return the size, digest, and installation binding for a database snapshot."""
    with snapshot.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return {
        "version": 1,
        "binding": keys.binding,
        "size": snapshot.stat().st_size,
        "sha256": digest,
    }


def _encode(metadata: dict) -> bytes:
    """Serialize backup metadata consistently for signing and validation."""
    return json.dumps(metadata, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _sign(metadata: dict, keys: InstallationKeys) -> str:
    """Authenticate backup metadata with the installation audit key."""
    return hmac.digest(keys.audit, b"StudyForge backup v1\0" + _encode(metadata), "sha256").hex()


def _extract_verified(archive: Path, snapshot: Path, keys: InstallationKeys) -> None:
    """Extract the snapshot only after checking the archive layout and signed manifest."""
    with ZipFile(archive) as backup:
        if sorted(backup.namelist()) != sorted((DATABASE_FILENAME, _MANIFEST_FILENAME)):
            raise PersistenceError(_INVALID)
        if backup.getinfo(_MANIFEST_FILENAME).file_size > 2048:
            raise PersistenceError(_INVALID)
        metadata = json.loads(backup.read(_MANIFEST_FILENAME))
        if not isinstance(metadata, dict):
            raise PersistenceError(_INVALID)
        mac = metadata.pop("mac")
        if not hmac.compare_digest(mac, _sign(metadata, keys)):
            raise PersistenceError(_INVALID)
        if metadata["size"] != backup.getinfo(DATABASE_FILENAME).file_size:
            raise PersistenceError(_INVALID)
        with backup.open(DATABASE_FILENAME) as source, snapshot.open("xb") as target:
            shutil.copyfileobj(source, target)
        if metadata != _metadata(snapshot, keys):
            raise PersistenceError(_INVALID)


def _publish_file(source: Path, destination: Path) -> None:
    """Copy a validated file into a new destination without replacing existing data."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    descriptor = os.open(destination, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as target, source.open("rb") as data:
            shutil.copyfileobj(data, target)
            target.flush()
            os.fsync(target.fileno())
    except OSError:
        destination.unlink(missing_ok=True)
        raise
