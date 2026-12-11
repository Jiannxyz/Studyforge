"""Application contracts for provider-independent educational assistance."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from services.application_errors import ApplicationError, ValidationError


class AITask(StrEnum):
    """User-directed external learning operations."""

    QUIZ = "Practice quiz"
    EXPLAIN = "Explain topic"
    SUMMARIZE = "Summarize material"
    FEEDBACK = "Answer feedback"


class AssistantError(ApplicationError):
    """A safe error suitable for the AI Study Assistant screen."""


@dataclass(frozen=True)
class AIRequest:
    """A bounded request for one owned topic, with explicit transfer consent."""

    topic_id: int
    task: AITask
    material: str = ""
    question: str = ""
    answer: str = ""
    difficulty: str = "Intermediate"
    question_count: int = 3
    consent: bool = False

    def __post_init__(self) -> None:
        if type(self.topic_id) is not int or self.topic_id < 1 or not isinstance(self.task, AITask):
            raise ValidationError("Choose a topic and learning task.")
        if self.difficulty not in ("Introductory", "Intermediate", "Advanced"):
            raise ValidationError("Choose a difficulty.")
        if type(self.question_count) is not int or not 1 <= self.question_count <= 6:
            raise ValidationError("Choose between 1 and 6 questions.")
        for label, value, limit in (
            ("material", self.material, 6000),
            ("question", self.question, 1000),
            ("answer", self.answer, 2000),
        ):
            if not isinstance(value, str) or len(value) > limit:
                raise ValidationError(f"Limit the {label} to {limit:,} characters.")
        if self.task == AITask.SUMMARIZE and not self.material.strip():
            raise ValidationError("Enter the learning notes you want summarized.")
        if self.task in (AITask.EXPLAIN, AITask.FEEDBACK) and not self.question.strip():
            raise ValidationError("Enter or select a question.")
        if self.task == AITask.FEEDBACK and not self.answer.strip():
            raise ValidationError("Enter the response you want feedback on.")


@dataclass(frozen=True)
class PracticeQuestion:
    """One validated multiple-choice question and its local answer key."""

    question: str
    options: tuple[str, ...]
    correct_index: int
    explanation: str


@dataclass(frozen=True)
class AssistantResult:
    """Validated educational content with the original provider and fetch time."""

    task: AITask
    generated_at: datetime
    provider: str
    model: str
    sections: tuple[tuple[str, tuple[str, ...]], ...] = ()
    questions: tuple[PracticeQuestion, ...] = ()
    cached: bool = False

    def quiz_score(self, selected: tuple[int, ...]) -> float:
        """Score a complete practice quiz locally on the existing percentage scale."""
        if (
            len(selected) != len(self.questions)
            or not self.questions
            or any(
                type(index) is not int or not 0 <= index < len(question.options)
                for question, index in zip(self.questions, selected, strict=True)
            )
        ):
            raise ValidationError("Choose one answer for every practice question.")
        correct = sum(
            index == question.correct_index
            for question, index in zip(self.questions, selected, strict=True)
        )
        return round(100 * correct / len(self.questions), 2)


class AIStudyService(Protocol):
    """Authenticated AI generation and local retrieval for one workspace."""

    async def generate(self, request: AIRequest) -> AssistantResult:
        """Authorize the topic, generate content and persist a validated response."""
        ...

    def last_result(self, topic_id: int, task: AITask) -> AssistantResult | None:
        """Retrieve a previous response under current access controls."""
        ...
