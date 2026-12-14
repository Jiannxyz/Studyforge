"""Small ASGI gateway for approved StudyForge devices. Run one instance per volume."""

import asyncio
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from services.ai_payload import INSTRUCTIONS, TEAM_MODEL, device_id, response_schema, signed_content
from services.ai_port import AITask, AssistantError, validate_fields
from services.llm_client import GeminiClient

_FIELDS = {
    AITask.QUIZ: {"material", "difficulty", "question_count"},
    AITask.EXPLAIN: {"material", "difficulty", "question"},
    AITask.SUMMARIZE: {"material"},
    AITask.FEEDBACK: {"material", "question", "answer"},
}


def _study_request(body: bytes) -> tuple[str, dict]:
    """Rebuild a bounded educational request with a server-controlled output schema."""
    data = json.loads(body.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError
    instruction = data.pop("instruction")
    task = next((task for task, value in INSTRUCTIONS.items() if instruction == value), None)
    topic = data.pop("topic")
    if not isinstance(topic, str) or not 1 <= len(topic) <= 120 or not topic.strip():
        raise ValueError
    if task is None or set(data) != _FIELDS[task]:
        raise ValueError
    validate_fields(task, **data)
    payload = {"instruction": INSTRUCTIONS[task], "topic": topic, **data}
    prompt = json.dumps(payload, ensure_ascii=False)
    prompt.encode("utf-8")
    return prompt, response_schema(task, data.get("question_count", 3))


def _reserve(path: Path, device: str, proof: bytes, now: int) -> bool:
    """Atomically count attempts before spending quota. Keep no lesson content."""
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS uses (proof BLOB PRIMARY KEY, device TEXT, sent INTEGER)"
        )
        db.execute("DELETE FROM uses WHERE sent <= ?", (now - 86400,))
        total, personal, latest = db.execute(
            "SELECT count(*), count(*) FILTER (WHERE device = ?), "
            "max(sent) FILTER (WHERE device = ?) FROM uses",
            (device, device),
        ).fetchone()
        if total >= 100 or personal >= 20 or (latest is not None and now - latest < 3):
            return False
        return (
            db.execute("INSERT OR IGNORE INTO uses VALUES (?, ?, ?)", (proof, device, now)).rowcount
            == 1
        )


class StudyGateway:
    """Validate device approval, signature, freshness, task shape and available quota."""

    def __init__(self, client: GeminiClient, approved: set[str], database: Path) -> None:
        """Use the server's own provider credentials and persistent request ledger."""
        self.client = client
        self.approved = approved
        self.database = database

    async def _handle(self, scope: dict, receive) -> tuple[int, bytes]:
        path = scope["path"]
        if path == "/health" and scope["method"] == "GET":
            return 200, b'{"status":"up"}'
        if scope["method"] != "POST" or path not in ("/v1/access", "/v1/generate"):
            return 404, b""
        headers = dict(scope["headers"])
        now = int(time.time())
        try:
            public = bytes.fromhex(headers[b"x-device"].decode("ascii"))
            fingerprint = device_id(public)
            if len(public) != 32 or fingerprint not in self.approved:
                return 403, b""
            timestamp = headers[b"x-time"].decode("ascii")
            if abs(int(timestamp) - now) > 120:
                return 401, b""
            proof = bytes.fromhex(headers[b"x-signature"].decode("ascii"))
            body = bytearray()
            async with asyncio.timeout(8):
                while True:
                    part = await receive()
                    if part["type"] != "http.request":
                        return 400, b""
                    body.extend(part["body"])
                    if len(body) > 65536:
                        return 413, b""
                    if not part["more_body"]:
                        break
            Ed25519PublicKey.from_public_bytes(public).verify(
                proof, signed_content(path, timestamp, bytes(body))
            )
        except (KeyError, ValueError, InvalidSignature):
            return 401, b""
        if not self.client.api_key:
            return 503, b""
        if path == "/v1/access":
            return 204, b""
        try:
            prompt, schema = _study_request(bytes(body))
        except (KeyError, TypeError, ValueError, RecursionError):
            return 400, b""
        if not await asyncio.to_thread(_reserve, self.database, fingerprint, proof, now):
            return 429, b""
        try:
            result = await self.client.generate(prompt, schema)
            output = json.dumps(result, ensure_ascii=False).encode("utf-8")
        except (AssistantError, ValueError, RecursionError):
            return 502, b""
        return 200, output

    async def __call__(self, scope: dict, receive, send) -> None:
        """Serve plain HTTP requests behind Railway TLS without exposing internal errors."""
        if scope["type"] != "http":
            raise RuntimeError("HTTP only")
        try:
            status, body = await self._handle(scope, receive)
        except Exception:
            # Never forward private provider responses or log request bodies and headers.
            status, body = 503, b""
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


def create_app() -> StudyGateway:
    """Start locked if no approved fingerprints or server key have been configured."""
    approved = os.environ.get("STUDYFORGE_APPROVED_DEVICES", "")
    return StudyGateway(
        GeminiClient(TEAM_MODEL, os.environ.get("GEMINI_API_KEY", "").strip()),
        {item.strip().lower() for item in approved.split(",") if item.strip()},
        Path("/data/usage.sqlite3"),
    )
