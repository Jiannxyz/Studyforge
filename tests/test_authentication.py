"""Exercise authentication against temporary SQLite and the real Argon2 verifier."""

import secrets
import sqlite3
from dataclasses import replace
from unittest.mock import Mock

import pytest

from data.audit_repository import AuditRepository
from data.db import initialize_database
from data.sqlite_connection import sqlite_transaction
from security.audit import AuditLog
from security.authentication import (
    Authentication,
    SessionUnavailableError,
    SignInError,
    hash_password,
)
from services.account_port import AuditFailure, AuditVerification, AuditVerificationStatus
from services.application_errors import PersistenceError, ValidationError


@pytest.fixture
def account(tmp_path):
    path = initialize_database(tmp_path / "authentication.db")
    password = secrets.token_urlsafe(32)
    encoded = hash_password(password)
    with sqlite_transaction(path) as connection:
        user_id = connection.execute(
            """
            INSERT INTO users (username, password_hash, display_name, is_active)
            VALUES (?, ?, ?, ?)
            """,
            ("fictional-student", encoded, "Fictional Student", 1),
        ).lastrowid
    audit = Mock()
    clock = Mock(return_value=1000)
    return path, user_id, password, encoded, audit, clock


def test_new_password_policy_and_argon2id_encoding(account):
    _, _, password, encoded, _, _ = account
    assert encoded.startswith("$argon2id$")
    assert hash_password(password) != encoded
    for candidate in ("a" * 11, "passwordpassword", "a" * 1025, "🌱" * 300):
        with pytest.raises(ValidationError):
            hash_password(candidate)


def test_session_lifecycle_and_audit_fields(account):
    path, user_id, password, _, audit, clock = account
    auth = Authentication(path, audit=audit, clock=clock)
    token = auth.sign_in(" FICTIONAL-STUDENT ", password)
    assert auth.validate_session(token) == user_id
    auth.reauthenticate(token, password)
    with sqlite_transaction(path) as connection:
        row = connection.execute("SELECT token_digest, expires_at FROM desktop_sessions").fetchone()
        assert len(row[0]) == 32 and token.encode() != row[0]
        assert row[1] == 2800
    clock.return_value = 2799
    assert auth.validate_session(token) == user_id
    clock.return_value = 2800
    with pytest.raises(SessionUnavailableError):
        auth.validate_session(token)
    auth.sign_out(token)
    with sqlite_transaction(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM desktop_sessions").fetchone() == (0,)
    assert [call.args[1:] for call in audit.call_args_list] == [
        ("sign_in", "success", user_id),
        ("reauthenticate", "success", user_id),
        ("sign_out", "success", user_id),
    ]


def test_throttling_survives_service_recreation_and_uses_generic_errors(account):
    path, user_id, password, _, audit, clock = account
    auth = Authentication(path, audit=audit, clock=clock)
    failures = []
    for username in ("missing-user", *("fictional-student",) * 5):
        with pytest.raises(SignInError) as error:
            auth.sign_in(username, secrets.token_urlsafe(32))
        failures.append(str(error.value))

    restarted = Authentication(path, audit=audit, clock=clock)
    with pytest.raises(SignInError, match="Could not sign in"):
        restarted.sign_in("fictional-student", password)
    assert len(set(failures)) == 1
    clock.return_value = 1900
    assert restarted.validate_session(restarted.sign_in("fictional-student", password)) == user_id


def test_deactivation_and_password_change_revoke_existing_sessions(account):
    path, user_id, password, _, audit, clock = account
    auth = Authentication(path, audit=audit, clock=clock)
    previous = auth.sign_in("fictional-student", password)
    with sqlite_transaction(path) as connection:
        connection.execute("UPDATE users SET is_active = 0 WHERE id = ?", (user_id,))
    with pytest.raises(SessionUnavailableError):
        auth.validate_session(previous)
    with pytest.raises(SignInError, match="Could not sign in"):
        auth.sign_in("fictional-student", password)
    with sqlite_transaction(path) as connection:
        connection.execute("UPDATE users SET is_active = 1 WHERE id = ?", (user_id,))
    with pytest.raises(SessionUnavailableError):
        auth.validate_session(previous)

    current = auth.sign_in("fictional-student", password)
    with sqlite_transaction(path) as connection:
        connection.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(secrets.token_urlsafe(32)), user_id),
        )
    with pytest.raises(SessionUnavailableError):
        auth.validate_session(current)


def test_failed_audit_prevents_sign_in_and_reports_failure_after_revocation(account):
    path, _, password, _, audit, clock = account
    auth = Authentication(path, audit=audit, clock=clock)
    audit.side_effect = PersistenceError("Audit storage is unavailable.")
    with pytest.raises(PersistenceError, match="Audit storage"):
        auth.sign_in("fictional-student", password)
    with sqlite_transaction(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM desktop_sessions").fetchone() == (0,)

    audit.side_effect = None
    token = auth.sign_in("fictional-student", password)
    audit.side_effect = PersistenceError("Audit storage is unavailable.")
    with pytest.raises(PersistenceError, match="Signed out"):
        auth.sign_out(token)
    with pytest.raises(SessionUnavailableError):
        auth.validate_session(token)


def test_real_audit_writer_signs_auth_activity_and_detects_edits(account):
    path, user_id, password, _, _, clock = account
    audit = AuditLog(secrets.token_bytes(32), clock=clock)
    auth = Authentication(path, audit=audit.record_authentication, clock=clock)
    with pytest.raises(SignInError):
        auth.sign_in("fictional-student", secrets.token_urlsafe(32))
    token = auth.sign_in("fictional-student", password)
    auth.sign_out(token)
    with sqlite_transaction(path) as connection:
        rows = connection.execute(
            "SELECT actor_id, action, outcome FROM security_audit ORDER BY event_id"
        ).fetchall()
        assert rows == [
            (user_id, "sign_in", "denied"),
            (user_id, "sign_in", "success"),
            (user_id, "sign_out", "success"),
        ]
        assert audit.verify_chain(connection) is True
        assert audit.verify_chain_detailed(connection) == AuditVerification(
            status=AuditVerificationStatus.VERIFIED, verified_entries=3
        )
        connection.execute("UPDATE security_audit SET outcome = 'failure' WHERE event_id = 2")
        assert audit.verify_chain(connection) is False
        assert audit.verify_chain_detailed(connection) == AuditVerification(
            status=AuditVerificationStatus.INVALID,
            first_invalid_entry_id=2,
            reason=AuditFailure.ENTRY_INTEGRITY_MISMATCH,
            verified_entries=1,
        )


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("missing", AuditFailure.MISSING_ENTRY),
        ("link", AuditFailure.PREVIOUS_LINK_MISMATCH),
        ("hmac", AuditFailure.ENTRY_INTEGRITY_MISMATCH),
        ("unavailable", AuditFailure.VERIFICATION_UNAVAILABLE),
    ],
)
def test_audit_diagnostic_reports_the_first_failure(account, monkeypatch, case, expected):
    path, _, _, _, _, clock = account
    audit = AuditLog(secrets.token_bytes(32), clock=clock)
    with sqlite_transaction(path) as connection:
        for _ in range(3):
            audit.append(connection, action="fixture", outcome="success", actor_id=None)
        first, second, third = AuditRepository(connection).in_order()

        def read_fixture(_):
            yield first
            if case == "unavailable":
                raise sqlite3.OperationalError("Fictional repository read failure.")
            if case == "missing":
                yield third
            elif case == "link":
                yield replace(second, previous_mac=bytes(32))
                yield replace(third, outcome="failure")
            else:
                yield replace(second, outcome="failure")

        monkeypatch.setattr(AuditRepository, "in_order", read_fixture)
        report = audit.verify_chain_detailed(connection)
        assert report.reason is expected
        assert report.verified_entries == 1
        if case == "unavailable":
            assert report.status is AuditVerificationStatus.UNAVAILABLE
            assert report.first_invalid_entry_id is None
        else:
            assert report.status is AuditVerificationStatus.INVALID
            assert report.first_invalid_entry_id == 2
        assert audit.verify_chain(connection) is False
