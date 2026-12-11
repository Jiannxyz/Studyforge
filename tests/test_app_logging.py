"""Verify operational log categories, redaction, and bounded file rotation."""

import asyncio
import sqlite3

import httpx
import pytest

from app_logging import desktop_log, logger
from data.sqlite_connection import sqlite_transaction
from services.ai_port import AssistantError
from services.llm_client import GeminiClient

_PRIVATE_INPUT = "fictional-private-content"


@pytest.fixture
def log_path(tmp_path, monkeypatch):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    return tmp_path / "studyforge.log"


@pytest.mark.parametrize(
    ("failure", "diagnostic", "feedback"),
    [
        ("timeout", "Gemini request timed out", "timed out"),
        ("offline", "Gemini transport failed", "Check your connection"),
        (400, "400, request rejected", "rejected the request"),
        (403, "403, authorization failed", "denied access"),
        (429, "429, rate limited", "request limit"),
        (503, "503, upstream error", "provider is unavailable"),
        ("malformed", "malformed or empty structured output", "invalid response"),
        ("too nested", "malformed or empty structured output", "invalid response"),
    ],
)
def test_provider_failures_are_logged_without_request_data(log_path, failure, diagnostic, feedback):
    def respond(request):
        if failure == "timeout":
            raise httpx.ReadTimeout(_PRIVATE_INPUT, request=request)
        if failure == "offline":
            raise httpx.ConnectError(_PRIVATE_INPUT, request=request)
        if failure == "malformed":
            return httpx.Response(200, content=_PRIVATE_INPUT.encode())
        if failure == "too nested":
            return httpx.Response(200, content=b"[" * 2000 + b"null" + b"]" * 2000)
        return httpx.Response(failure, content=_PRIVATE_INPUT.encode())

    client = GeminiClient("fictional-model", _PRIVATE_INPUT, transport=httpx.MockTransport(respond))
    with desktop_log(), pytest.raises(AssistantError, match=feedback):
        asyncio.run(client.generate(_PRIVATE_INPUT, {}))

    output = log_path.read_text(encoding="utf-8")
    assert diagnostic in output
    for excluded in (_PRIVATE_INPUT, "fictional-model", "https://", "Traceback"):
        assert excluded not in output


def test_sqlite_failure_gets_a_generic_log_entry(log_path):
    database = log_path.parent / "fictional-private-directory" / "studyforge.db"
    with desktop_log(), pytest.raises(sqlite3.OperationalError), sqlite_transaction(database):
        pytest.fail("A connection should not open in a missing directory.")
    output = log_path.read_text(encoding="utf-8")
    assert "could not complete a SQLite operation" in output
    assert database.parent.name not in output and "Traceback" not in output


def test_invalid_prompt_encoding_gets_safe_feedback(log_path):
    def respond(_):
        pytest.fail("Invalid text should not reach the provider.")

    client = GeminiClient("fictional-model", _PRIVATE_INPUT, transport=httpx.MockTransport(respond))
    with desktop_log(), pytest.raises(AssistantError, match="invalid text"):
        asyncio.run(client.generate("\ud800", {}))
    assert "invalid text encoding" in log_path.read_text(encoding="utf-8")


def test_operational_log_retains_two_bounded_backups(log_path):
    with desktop_log():
        for _ in range(4000):
            logger.warning("Fictional fixed diagnostic %s", "x" * 200)
    logs = sorted(log_path.parent.glob("studyforge.log*"))
    assert [path.name for path in logs] == [
        "studyforge.log",
        "studyforge.log.1",
        "studyforge.log.2",
    ]
    assert all(path.stat().st_size <= 256 * 1024 for path in logs)
