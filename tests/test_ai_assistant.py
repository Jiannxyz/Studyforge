"""Verify the real assistant flow with a disposable database and mock provider transport."""

import asyncio
import json
from datetime import date
from traceback import format_exception

import flet as ft
import httpx
import pytest
from test_production_hardening import add_account, sign_in
from test_production_hardening import installation as hardening_installation
from test_production_security import _desktop, _field, _find, _sign_in_view, _texts

from data.assistant_device import device_key
from data.sqlite_connection import sqlite_transaction
from ml.contracts import RiskSource
from security.authentication import SessionUnavailableError
from security.authorization import AuthorizationDenied
from services.academic_contracts import AssessmentResultDraft, CourseDraft, TopicDraft
from services.ai_learning import ProductionAIStudy
from services.ai_payload import device_id
from services.ai_port import AIRequest, AITask, AssistantError
from services.application_errors import StalePlanError
from services.llm_client import GeminiClient, HostedAssistant

__all__ = ["hardening_installation"]

_QUIZ = {
    "questions": [
        {
            "question": "What is two plus two?",
            "options": ["1", "2", "4", "8"],
            "correct_index": 2,
            "explanation": "Add two twice.",
        }
    ]
}


@pytest.fixture
def installation(request):
    """Reuse the temporary, production-backed StudyForge installation."""
    return request.getfixturevalue("hardening_installation")


def _envelope(content):
    return {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {"parts": [{"text": json.dumps(content)}]},
            }
        ]
    }


def _install_transport(monkeypatch, handler):
    def client_factory(access, keys):
        client = GeminiClient(
            "fictional-test-model",
            "test-only-credential",
            transport=httpx.MockTransport(handler),
        )
        return ProductionAIStudy(access, keys, lambda: client)

    monkeypatch.setattr("security.accounts.ProductionAIStudy", client_factory)


def _topic(services):
    course = services.courses.create_course(CourseDraft(code="AI-101", name="Demo maths")).record
    return services.topics.create_topic(
        course.course_id, TopicDraft(title="Fictional arithmetic", difficulty=2)
    ).record


def test_request_sends_only_scoped_fields_and_practice_refreshes_state(installation, monkeypatch):
    seen = []

    def respond(request):
        assert request.headers["x-goog-api-key"] == "test-only-credential"
        assert "test-only-credential" not in str(request.url)
        body = json.loads(request.content)
        content = json.loads(body["contents"][0]["parts"][0]["text"])
        assert content["topic"] == "Fictional arithmetic"
        assert content["material"] == "Fictional exercise"
        assert content["question_count"] == 1 and content["difficulty"] == "Advanced"
        assert set(content) == {"instruction", "topic", "material", "difficulty", "question_count"}
        seen.append(request)
        return httpx.Response(200, json=_envelope(_QUIZ))

    _install_transport(monkeypatch, respond)
    database, _, _ = installation
    _, password = add_account(installation, "ai-student", "Student")
    learner = sign_in(database, "ai-student", password)
    workspace = learner.workspace
    topic = _topic(workspace.services)
    vm = workspace.ai
    vm.load_topics()
    vm.select(topic.topic_id, AITask.QUIZ)
    with pytest.raises(AssistantError, match="Confirm"):
        asyncio.run(workspace.services.ai.generate(AIRequest(topic.topic_id, AITask.QUIZ)))
    assert not seen

    for n in range(2):
        assert workspace.assessments.record_assessment_result(
            topic.topic_id, f"Assessment {n}", date.today(), 40 + n
        )
    assert workspace.dashboard.refresh()
    assert (
        workspace.dashboard.dashboard.ranked_topics[0].prediction.source == RiskSource.INSUFFICIENT
    )
    initial = workspace.services.planner.preview_plan(date.today(), 30)
    asyncio.run(
        vm.generate(
            AIRequest(
                topic.topic_id,
                AITask.QUIZ,
                material="Fictional exercise",
                difficulty="Advanced",
                question_count=1,
                consent=True,
            )
        )
    )
    assert len(seen) == 1 and vm.result and not vm.result.cached
    vm.grade(())
    assert vm.error and vm.score is None
    vm.grade((2,))
    assert (
        vm.score == 100
        and len(workspace.services.assessments.list_assessment_results(topic.topic_id)) == 2
    )
    assert vm.save_practice() and not vm.save_practice()
    assert workspace.dashboard.dashboard.ranked_topics[0].prediction.source == RiskSource.MODEL
    assert any(
        item.assessment_name.startswith("AI practice")
        for item in workspace.services.assessments.list_assessment_results(topic.topic_id)
    )
    assert (
        workspace.services.planner.preview_plan(date.today(), 30).allocations != initial.allocations
    )
    with pytest.raises(StalePlanError):
        workspace.services.planner.save_plan(initial)
    with sqlite_transaction(database) as connection:
        (content, fingerprint) = connection.execute(
            "SELECT protected_content, fingerprint FROM ai_response_cache"
        ).fetchone()
        assert (
            content.startswith("fernet:") and "two plus" not in content and len(fingerprint) == 64
        )
    assert learner.sign_out()
    reader = sign_in(database, "ai-student", password)
    cached = reader.workspace.services.ai.last_result(topic.topic_id, AITask.QUIZ)
    assert cached.cached and cached.questions[0].correct_index == 2
    _, peer_password = add_account(installation, "ai-other", "Student")
    peer = sign_in(database, "ai-other", peer_password)
    with pytest.raises(AuthorizationDenied):
        peer.workspace.services.ai.last_result(topic.topic_id, AITask.QUIZ)


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (400, "rejected"),
        (401, "denied"),
        (403, "denied"),
        (404, "model"),
        (429, "limit"),
        (503, "unavailable"),
    ],
)
def test_provider_status_maps_to_safe_feedback(status, message):
    client = GeminiClient(
        "sample-model",
        "dummy",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(status, text="provider body must stay private")
        ),
    )
    with pytest.raises(AssistantError, match=message) as error:
        asyncio.run(client.generate("fictional material", {}))
    assert "provider body" not in str(error.value)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"{"),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}),
        httpx.Response(200, json={"candidates": [{"finishReason": "MAX_TOKENS"}]}),
    ],
)
def test_invalid_or_filtered_provider_payload_fails(response):
    client = GeminiClient(
        "sample-model", "dummy", transport=httpx.MockTransport(lambda _: response)
    )
    with pytest.raises(AssistantError):
        asyncio.run(client.generate("fictional material", {}))


@pytest.mark.parametrize(
    "exception", [httpx.ConnectError, httpx.ReadTimeout, httpx.LocalProtocolError]
)
def test_unavailable_network_has_a_safe_message(exception):
    def unavailable(request):
        raise exception("private exception message", request=request)

    client = GeminiClient("sample-model", "dummy", transport=httpx.MockTransport(unavailable))
    with pytest.raises(AssistantError, match="saved response") as error:
        asyncio.run(client.generate("fictional material", {}))
    assert "private exception" not in "".join(format_exception(error.value))


@pytest.mark.parametrize("invalid_fields", [{"options": ["4"] * 4}, {"question": "\ud800"}])
def test_failed_generation_preserves_saved_response(installation, monkeypatch, invalid_fields):
    replies = iter([_QUIZ, {"questions": [{**_QUIZ["questions"][0], **invalid_fields}]}])
    _install_transport(monkeypatch, lambda _: httpx.Response(200, json=_envelope(next(replies))))
    database, _, _ = installation
    _, password = add_account(installation, "ai-cache", "Student")
    workspace = sign_in(database, "ai-cache", password).workspace
    topic = _topic(workspace.services)
    request = AIRequest(topic.topic_id, AITask.QUIZ, question_count=1, consent=True)
    clock = iter(range(0, 100, 5))
    monkeypatch.setattr("services.ai_learning.monotonic", lambda: next(clock))
    original = asyncio.run(workspace.services.ai.generate(request))
    with pytest.raises(AssistantError, match="format"):
        asyncio.run(workspace.services.ai.generate(request))
    cached = workspace.services.ai.last_result(topic.topic_id, AITask.QUIZ)
    assert cached.cached and cached.generated_at == original.generated_at


@pytest.mark.parametrize(
    ("task", "inputs", "keys"),
    [
        (AITask.EXPLAIN, {"question": "Why?"}, ("overview", "steps", "examples")),
        (
            AITask.SUMMARIZE,
            {"material": "Fictional note"},
            (
                "summary",
                "key_concepts",
                "review_points",
            ),
        ),
        (
            AITask.FEEDBACK,
            {"question": "What is 2 + 2?", "answer": "Four"},
            (
                "strengths",
                "corrections",
                "next_steps",
            ),
        ),
    ],
)
def test_text_tasks_are_structured(installation, monkeypatch, task, inputs, keys):
    def respond(request):
        body = json.loads(request.content)
        prompt = json.loads(body["contents"][0]["parts"][0]["text"])
        relevant = {
            AITask.EXPLAIN: {"material", "difficulty", "question"},
            AITask.SUMMARIZE: {"material"},
            AITask.FEEDBACK: {"material", "question", "answer"},
        }
        assert set(prompt) == relevant[task] | {"instruction", "topic"}
        return httpx.Response(200, json=_envelope({key: ["Fictional result"] for key in keys}))

    _install_transport(monkeypatch, respond)
    database, _, _ = installation
    _, password = add_account(installation, "ai-text", "Student")
    workspace = sign_in(database, "ai-text", password).workspace
    topic = _topic(workspace.services)
    input_values = {"question": "Other fictional question", "answer": "Other sample", **inputs}
    response = asyncio.run(
        workspace.services.ai.generate(
            AIRequest(topic.topic_id, task, consent=True, **input_values)
        )
    )
    assert response.task == task and len(response.sections) == 3
    assert not response.questions


def test_missing_provider_configuration_is_reported_before_transmission():
    client = GeminiClient("", "")
    with pytest.raises(AssistantError, match="GEMINI_API_KEY"):
        asyncio.run(client.generate("fictional material", {}))


def test_control_character_in_api_key_is_rejected_before_transmission():
    def unexpected_request(_):
        pytest.fail("An invalid header should never reach the transport.")

    client = GeminiClient(
        "sample-model", "dummy\x00", transport=httpx.MockTransport(unexpected_request)
    )
    with pytest.raises(AssistantError, match="configured Gemini API key is invalid"):
        asyncio.run(client.generate("fictional material", {}))


def test_logout_discards_in_flight_response(installation, monkeypatch):
    entered = asyncio.Event()
    complete = asyncio.Event()

    async def delayed(_):
        entered.set()
        await complete.wait()
        return httpx.Response(200, json=_envelope(_QUIZ))

    _install_transport(monkeypatch, delayed)
    database, _, _ = installation
    _, password = add_account(installation, "ai-logout", "Student")
    learner = sign_in(database, "ai-logout", password)
    workspace = learner.workspace
    topic = _topic(workspace.services)

    async def exercise():
        pending = asyncio.create_task(
            workspace.services.ai.generate(
                AIRequest(topic.topic_id, AITask.QUIZ, question_count=1, consent=True)
            )
        )
        await asyncio.wait_for(entered.wait(), timeout=5)
        with pytest.raises(AssistantError, match="another AI request"):
            await workspace.services.ai.generate(
                AIRequest(topic.topic_id, AITask.QUIZ, consent=True)
            )
        assert learner.sign_out() and workspace.ai.closed
        complete.set()
        with pytest.raises(SessionUnavailableError):
            await pending

    asyncio.run(exercise())
    fresh = sign_in(database, "ai-logout", password)
    assert fresh.workspace.services.ai.last_result(topic.topic_id, AITask.QUIZ) is None


def test_planner_practice_opens_the_allocated_topic_without_sending_input(
    installation, monkeypatch
):
    sent = []
    _install_transport(monkeypatch, sent.append)
    database, _, _ = installation
    _, password = add_account(installation, "ai-planner", "Student")
    services = sign_in(database, "ai-planner", password).workspace.services
    first = _topic(services)
    practice = services.topics.create_topic(
        first.course_id, TopicDraft(title="Fictional recall practice")
    ).record
    services.assessments.record_assessment_result(
        practice.topic_id,
        AssessmentResultDraft(
            assessment_name="Fictional quiz", attempted_on=date.today(), score_percent=20
        ),
    )
    _, root, _ = _desktop(database, monkeypatch)
    _sign_in_view(root, "ai-planner", password)
    _find(root, ft.TextButton, "Study planner").on_click(None)
    _find(root, ft.TextButton, "Generate preview").on_click(None)
    _find(root, ft.TextButton, "Practice this topic").on_click(None)
    assert _find(root, ft.Dropdown, "Topic").value == str(practice.topic_id)
    assert _find(root, ft.Dropdown, "Learning task").value == AITask.QUIZ.value
    assert not _find(root, ft.Checkbox, "Allow external processing").value
    assert sent == []


def test_hosted_screen_shows_approval_id_before_consent_and_keeps_notes_local(
    installation, monkeypatch, tmp_path
):
    sent = []

    def deny(request):
        sent.append(request)
        return httpx.Response(403)

    def client_factory(access, keys):
        client = HostedAssistant(httpx.MockTransport(deny))
        return ProductionAIStudy(access, keys, lambda: client)

    monkeypatch.setattr("security.accounts.ProductionAIStudy", client_factory)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    database, _, _ = installation
    _, password = add_account(installation, "hosted-student", "Student")
    _topic(sign_in(database, "hosted-student", password).workspace.services)
    _, root, _ = _desktop(database, monkeypatch)
    _sign_in_view(root, "hosted-student", password)
    _find(root, ft.TextButton, "AI Study Assistant").on_click(None)
    fingerprint = device_id(device_key().public_key().public_bytes_raw())
    assert any(fingerprint in text for text in _texts(root) if text)
    _field(root, "Learning notes or context", "Fictional study notes")
    generate = _find(root, ft.Button, "Generate")
    asyncio.run(generate.on_click(None))
    assert sent == []
    _find(root, ft.Checkbox, "Allow external processing").value = True
    asyncio.run(generate.on_click(None))
    assert len(sent) == 1 and not sent[0].content
    assert any("approve this device" in text for text in _texts(root) if text)


def test_flet_generation_shows_loading_and_renders_a_valid_quiz(installation, monkeypatch):
    entered = asyncio.Event()
    complete = asyncio.Event()

    async def delayed(_):
        entered.set()
        await complete.wait()
        return httpx.Response(200, json=_envelope(_QUIZ))

    _install_transport(monkeypatch, delayed)
    database, _, _ = installation
    _, password = add_account(installation, "ai-ui", "Student")
    _topic(sign_in(database, "ai-ui", password).workspace.services)
    _, root, _ = _desktop(database, monkeypatch)
    _sign_in_view(root, "ai-ui", password)
    _find(root, ft.TextButton, "AI Study Assistant").on_click(None)
    task_picker = _find(root, ft.Dropdown, "Learning task")
    assert [choice.key for choice in task_picker.options] == [task.value for task in AITask]
    task_picker.value = AITask.SUMMARIZE.value
    task_picker.on_select(None)
    assert _find(root, ft.TextField, "Learning notes or context").visible
    assert not _find(root, ft.TextField, "Question count (1–6)").visible
    task_picker.value = AITask.QUIZ.value
    task_picker.on_select(None)
    generate = _find(root, ft.Button, "Generate")
    _field(root, "Question count (1–6)", "1")
    _find(root, ft.Checkbox, "Allow external processing").value = True

    async def exercise():
        pending = asyncio.create_task(generate.on_click(None))
        await asyncio.wait_for(entered.wait(), timeout=5)
        assert generate.disabled
        _find(root, ft.TextButton, "Dashboard").on_click(None)
        _find(root, ft.TextButton, "AI Study Assistant").on_click(None)
        reopened = _find(root, ft.Button, "Generate")
        assert reopened.disabled
        complete.set()
        await pending
        assert not reopened.disabled
        assert "1. What is two plus two?" in _texts(root)

    asyncio.run(exercise())
