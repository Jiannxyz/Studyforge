"""Exercise both sides of the hosted StudyForge contract with fictional inputs."""

import asyncio
import json
import sys
import time

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from data.assistant_device import device_key
from gateway.app import StudyGateway, _reserve, create_app
from services.ai_payload import TEAM_MODEL, TEAM_ORIGIN, build_prompt, device_id, response_schema
from services.ai_port import AIRequest, AITask, AssistantError
from services.llm_client import GeminiClient, HostedAssistant, _headers, configured_client


@pytest.fixture
def identity(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    return device_key()


def _id(key):
    return device_id(key.public_key().public_bytes_raw())


def _gateway(tmp_path, key, handler):
    client = GeminiClient(TEAM_MODEL, "test-only-token", transport=httpx.MockTransport(handler))
    return StudyGateway(client, {_id(key)}, tmp_path / "ledger.sqlite3")


def test_packaged_client_uses_team_service_without_setup(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("STUDYFORGE_LLM_PROVIDER", raising=False)
    assert isinstance(configured_client(), HostedAssistant)
    monkeypatch.setenv("GEMINI_API_KEY", "developer-only")
    assert isinstance(configured_client(), GeminiClient)
    monkeypatch.setenv("STUDYFORGE_LLM_PROVIDER", "gemini")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert isinstance(configured_client(), HostedAssistant)


def test_approval_is_persistent_and_profile_specific(identity, monkeypatch, tmp_path):
    assert _id(device_key()) == _id(identity)
    if sys.platform == "win32":
        protected = (tmp_path / "StudyForge" / ".studyforge-assistant-device").read_bytes()
        assert identity.private_bytes_raw() not in protected
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "other-profile"))
    if sys.platform == "win32":
        assert _id(device_key()) == _id(identity)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "other-profile"))
    assert _id(device_key()) != _id(identity)


@pytest.mark.parametrize("task", list(AITask))
def test_approved_generation_uses_only_fixed_study_tasks(task, identity, tmp_path):
    seen = []

    def reply(request):
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": '{"result":"example"}'}]},
                    }
                ]
            },
        )

    app = _gateway(tmp_path, identity, reply)
    client = HostedAssistant(httpx.ASGITransport(app=app))
    request = AIRequest(777, task, "Notes", "Why?", "Response", consent=True)
    prompt = build_prompt("Fictional topic", request)
    assert asyncio.run(client.generate(prompt, {"arbitrary": "ignored"})) == {"result": "example"}
    assert len(seen) == 1
    upstream = seen[0]
    assert upstream.url.host == "generativelanguage.googleapis.com"
    assert upstream.headers["x-goog-api-key"] == "test-only-token"
    assert "x-device" not in upstream.headers
    assert _id(identity).encode() not in upstream.content
    payload = json.loads(upstream.content)
    assert payload["generationConfig"]["responseJsonSchema"] == response_schema(task, 3)
    assert json.loads(payload["contents"][0]["parts"][0]["text"]) == json.loads(prompt)
    assert "topic_id" not in prompt
    assert b"Fictional topic" not in app.database.read_bytes()


def test_unapproved_device_sends_no_lesson_and_gets_only_public_id(identity):
    requests = []

    def reject(request):
        requests.append(request)
        return httpx.Response(403, text="private failure detail")

    with pytest.raises(AssistantError, match=_id(identity)) as result:
        asyncio.run(HostedAssistant(httpx.MockTransport(reject)).generate("private lesson", {}))
    assert len(requests) == 1 and requests[0].url.path == "/v1/access"
    assert not requests[0].content and "x-goog-api-key" not in requests[0].headers
    assert "private" not in str(result.value)


def test_provider_failure_is_distinct_from_device_denial(identity):
    def unavailable(request):
        if request.url.path == "/v1/access":
            return httpx.Response(204)
        return httpx.Response(502, text="private upstream detail")

    client = HostedAssistant(httpx.MockTransport(unavailable))
    with pytest.raises(AssistantError, match="Gemini could not complete") as result:
        asyncio.run(client.generate("Fictional lesson", {}))
    assert "private" not in str(result.value)
    assert _id(identity) not in str(result.value)


def test_missing_approval_or_provider_key_fails_closed(identity, monkeypatch):
    monkeypatch.delenv("STUDYFORGE_APPROVED_DEVICES", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    client = HostedAssistant(httpx.ASGITransport(app=create_app()))
    with pytest.raises(AssistantError, match=_id(identity)):
        asyncio.run(client.generate("lesson", {}))
    monkeypatch.setenv("STUDYFORGE_APPROVED_DEVICES", _id(identity))
    client = HostedAssistant(httpx.ASGITransport(app=create_app()))
    with pytest.raises(AssistantError, match="unavailable"):
        asyncio.run(client.generate("lesson", {}))


def test_generation_endpoint_rechecks_proof_payload_and_quota(tmp_path, identity):
    requests = []

    def provider(request):
        requests.append(request)
        return httpx.Response(403, text="private upstream detail")

    app = _gateway(tmp_path, identity, provider)
    path = "/v1/generate"
    body = build_prompt("Topic", AIRequest(1, AITask.QUIZ)).encode()
    headers = _headers(identity, path, body)

    async def send(data, proof):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=TEAM_ORIGIN
        ) as client:
            reply = await client.post(path, content=data, headers=proof)
            assert not reply.content
            return reply.status_code

    assert asyncio.run(send(body, {})) == 401
    other = Ed25519PrivateKey.generate()
    assert asyncio.run(send(body, _headers(other, path, body))) == 403
    assert asyncio.run(send(body, _headers(identity, "/v1/access", body))) == 401
    assert asyncio.run(send(body + b" ", headers)) == 401
    assert asyncio.run(send(body, {**headers, "X-Time": "1"})) == 401
    for invalid in (
        {"model": "other"},
        {"question_count": 7},
        {"instruction": "other"},
        {"material": "x" * 6001},
        {"topic": ""},
    ):
        data = json.dumps({**json.loads(body), **invalid}).encode()
        assert asyncio.run(send(data, _headers(identity, path, data))) == 400
    assert not requests
    assert asyncio.run(send(body, headers)) == 502
    assert asyncio.run(send(body, headers)) == 429
    assert len(requests) == 1


def test_usage_persists_across_connections_with_replay_and_team_caps(tmp_path):
    path = tmp_path / "usage.sqlite3"
    now = int(time.time())
    for group in range(5):
        for i in range(20):
            proof = bytes([group, i])
            assert _reserve(path, str(group), proof, now + i * 3)
        assert not _reserve(path, str(group), b"excess", now + 90)
    assert not _reserve(path, "new", b"excess", now + 90)
    assert _reserve(path, "new", b"excess", now + 86500)
    assert not _reserve(path, "new", b"excess", now + 86510)
