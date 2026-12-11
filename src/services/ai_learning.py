"""Validate educational responses and compose the existing protected service gate."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from time import monotonic

from app_logging import logger
from data.ai_repository import AIResponseRepository, CachedGeneration
from data.repositories import TopicRepository
from security.keys import InstallationKeys
from security.protected_operations import ProtectedOperations
from services.ai_port import AIRequest, AITask, AssistantError, AssistantResult, PracticeQuestion
from services.llm_client import LLMClient, configured_client

_SECTIONS = {
    AITask.EXPLAIN: {
        "overview": "Overview",
        "steps": "Step by step",
        "examples": "Examples",
    },
    AITask.SUMMARIZE: {
        "summary": "Summary",
        "key_concepts": "Key concepts",
        "review_points": "Review points",
    },
    AITask.FEEDBACK: {
        "strengths": "What worked",
        "corrections": "Corrections",
        "next_steps": "Next steps",
    },
}
_INSTRUCTIONS = {
    AITask.QUIZ: "Create a multiple-choice practice quiz with exactly one correct option per item.",
    AITask.EXPLAIN: "Answer the learner's question with clear steps and educational examples.",
    AITask.SUMMARIZE: "Summarize the supplied notes. Identify concepts and useful review points.",
    AITask.FEEDBACK: "Give constructive feedback with corrections and improvements. Do not grade.",
}


def _schema(task: AITask, count: int) -> dict:
    """Build the expected JSON result schema for the requested learning task."""

    def string_array(low: int, high: int) -> dict:
        """Describe a bounded list of educational text entries."""
        return {"type": "array", "items": {"type": "string"}, "minItems": low, "maxItems": high}

    if task != AITask.QUIZ:
        props = {key: string_array(1, 6) for key in _SECTIONS[task]}
    else:
        item = {
            "question": {"type": "string"},
            "options": string_array(4, 4),
            "correct_index": {"type": "integer", "minimum": 0, "maximum": 3},
            "explanation": {"type": "string"},
        }
        props = {
            "questions": {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": {"type": "object", "properties": item, "required": list(item)},
            }
        }
    return {"type": "object", "properties": props, "required": list(props)}


def _text(value: object, size: int) -> str:
    """Read bounded text and verify that it can be encoded for storage."""
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= size:
        raise ValueError("Expected bounded educational text.")
    text = value.strip()
    # Validate text before sending it to the UI or the UTF-8 encrypted cache.
    text.encode("utf-8")
    return text


def _items(value: object, minimum: int, maximum: int) -> list:
    """Validate the number of members in a provider output list."""
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError("Unexpected number of educational items.")
    return value


def _question(raw: dict) -> PracticeQuestion:
    """Validate and project one structured multiple-choice question."""
    if set(raw) != {"question", "options", "correct_index", "explanation"}:
        raise ValueError("Unexpected practice format.")
    options = tuple(_text(item, 400) for item in _items(raw["options"], 4, 4))
    index = raw["correct_index"]
    if type(index) is not int or index not in range(4):
        raise ValueError("Choose one correct option.")
    if len({" ".join(option.casefold().split()) for option in options}) != len(options):
        raise ValueError("Repeated options.")
    return PracticeQuestion(
        _text(raw["question"], 800), options, index, _text(raw["explanation"], 1500)
    )


def _parse(
    raw: dict, task: AITask, record: CachedGeneration, expected: int | None = None
) -> AssistantResult:
    """Convert a validated payload to a safe presentation result or raise a friendly error."""
    base = AssistantResult(task, record.generated_at, record.provider, record.model)
    try:
        if task == AITask.QUIZ:
            if set(raw) != {"questions"}:
                raise ValueError("Expected questions.")
            items = _items(raw["questions"], expected or 1, expected or 6)
            questions = tuple(_question(item) for item in items)
            if len({" ".join(item.question.casefold().split()) for item in questions}) != len(
                items
            ):
                raise ValueError("Repeated questions.")
            return replace(base, questions=questions)
        sections = _SECTIONS[task]
        if set(raw) != set(sections):
            raise ValueError("Unexpected response sections.")
        return replace(
            base,
            sections=tuple(
                (label, tuple(_text(item, 1800) for item in _items(raw[key], 1, 6)))
                for key, label in sections.items()
            ),
        )
    except (KeyError, TypeError, ValueError):
        logger.warning("Study Assistant output did not match the learning format.")
        raise AssistantError(
            "The AI response did not match the requested learning format."
        ) from None


def _prompt(title: str, request: AIRequest) -> str:
    """Serialize only the request fields required for the selected learning task."""
    data: dict[str, str | int] = {"instruction": _INSTRUCTIONS[request.task], "topic": title}
    match request.task:
        case AITask.QUIZ:
            data.update(
                material=request.material.strip(),
                difficulty=request.difficulty,
                question_count=request.question_count,
            )
        case AITask.EXPLAIN:
            data.update(
                material=request.material.strip(),
                difficulty=request.difficulty,
                question=request.question.strip(),
            )
        case AITask.SUMMARIZE:
            data["material"] = request.material.strip()
        case AITask.FEEDBACK:
            data.update(
                material=request.material.strip(),
                question=request.question.strip(),
                answer=request.answer.strip(),
            )
    return json.dumps(data, ensure_ascii=False)


class ProductionAIStudy:
    """Authorize each external request and bind cache access to one live session."""

    def __init__(
        self,
        access: ProtectedOperations,
        keys: InstallationKeys,
        client: Callable[[], LLMClient] = configured_client,
    ) -> None:
        """Bind the AI service to the account boundary, storage keys, and provider factory."""
        self._access = access
        self._keys = keys
        self._client = client
        self._running = asyncio.Lock()
        self._next_request = 0.0

    def last_result(self, topic_id: int, task: AITask) -> AssistantResult | None:
        """Load the latest successful response for this item without using a provider."""
        if not isinstance(task, AITask):
            raise AssistantError("Choose a learning task.")
        record = self._access.run(
            "topic:read",
            lambda connection, actor: AIResponseRepository(connection).get(actor, topic_id, task),
            scope=("topic", topic_id),
        )
        if record is None:
            return None
        try:
            raw = json.loads(self._keys.reveal_text(record.protected_content))
        except ValueError:
            logger.warning("Study Assistant could not decode a saved response.")
            raise AssistantError("The saved AI response could not be read.") from None
        return replace(_parse(raw, task, record), cached=True)

    async def generate(self, request: AIRequest) -> AssistantResult:
        """Send only chosen learning material and persist after rechecking access."""
        if request.consent is not True:
            raise AssistantError("Confirm that the selected material may be sent to the provider.")
        if self._running.locked() or monotonic() < self._next_request:
            logger.warning("Study Assistant request blocked by the local rate limit.")
            raise AssistantError("Wait before sending another AI request.")
        async with self._running:
            title = await asyncio.to_thread(
                self._access.run,
                "topic:read",
                lambda connection, _: TopicRepository(connection).get(request.topic_id).title,
                scope=("topic", request.topic_id),
            )
            client = self._client()
            prompt = _prompt(title, request)
            self._next_request = monotonic() + 3
            raw = await client.generate(prompt, _schema(request.task, request.question_count))
            record = CachedGeneration("", client.provider, client.model, datetime.now(UTC))
            expected = request.question_count if request.task == AITask.QUIZ else None
            validated = _parse(raw, request.task, record, expected)
            record = replace(
                record,
                protected_content=self._keys.protect_text(json.dumps(raw, ensure_ascii=False)),
            )
            fingerprint = sha256(
                f"{client.provider}\0{client.model}\0{prompt}".encode()
            ).hexdigest()
            # The live ownership and session check runs again after network I/O.
            await asyncio.to_thread(
                self._access.run,
                "topic:read",
                lambda connection, actor: AIResponseRepository(connection).save(
                    actor, request.topic_id, request.task, fingerprint, record
                ),
                scope=("topic", request.topic_id),
                write=True,
                action="ai.response.cache",
            )
            return validated
