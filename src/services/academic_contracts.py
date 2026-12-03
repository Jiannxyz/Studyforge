"""Business data exchanged by academic services. Records represent active service results."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from services.learning_engine import LearningRisk


def _integer(value: int, label: str, lower: int, upper: int | None = None) -> None:
    if type(value) is not int or value < lower or (upper is not None and value > upper):
        raise ValueError(f"Invalid {label}")


def _text(value: str, limit: int, label: str) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError(f"Invalid {label}")
    return value.strip()


class SessionStatus(StrEnum):
    """Academic study-session workflow states."""

    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    MISSED = "missed"


@dataclass(frozen=True, kw_only=True)
class CourseDraft:
    """Editable course information."""

    code: str
    name: str
    description: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", _text(self.code, 20, "code"))
        object.__setattr__(self, "name", _text(self.name, 100, "name"))
        if not isinstance(self.description, str) or len(self.description) > 500:
            raise ValueError("Invalid course description")


@dataclass(frozen=True, kw_only=True)
class CourseView(CourseDraft):
    """An active course with its stable ID."""

    course_id: int

    def __post_init__(self) -> None:
        super().__post_init__()
        _integer(self.course_id, "course ID", 1)


@dataclass(frozen=True, kw_only=True)
class TopicDraft:
    """Editable topic fields, including its next outstanding assessment date."""

    title: str
    difficulty: int = 3
    next_assessment_on: date | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "title", _text(self.title, 120, "topic title"))
        _integer(self.difficulty, "difficulty", 1, 5)
        if self.next_assessment_on is not None and type(self.next_assessment_on) is not date:
            raise ValueError("Expected a local assessment date")


@dataclass(frozen=True, kw_only=True)
class TopicRecord(TopicDraft):
    """Active topic before learning metrics are computed."""

    topic_id: int
    course_id: int

    def __post_init__(self) -> None:
        super().__post_init__()
        _integer(self.topic_id, "topic ID", 1)
        _integer(self.course_id, "course ID", 1)


@dataclass(frozen=True, kw_only=True)
class TopicView(TopicRecord):
    """Topic detail with derived learning metrics."""

    mastery_percent: float | None
    risk_level: LearningRisk


@dataclass(frozen=True, kw_only=True)
class AssessmentResultDraft:
    """One assessment attempt or a correction to that attempt."""

    assessment_name: str
    attempted_on: date
    score_percent: float
    attempt_no: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "assessment_name", _text(self.assessment_name, 120, "assessment"))
        _integer(self.attempt_no, "attempt number", 1)
        if type(self.attempted_on) is not date:
            raise ValueError("Expected a local attempt date")
        if type(self.score_percent) not in (int, float) or not 0 <= self.score_percent <= 100:
            raise ValueError("Score must be a finite percentage from 0 to 100")
        if Decimal(str(self.score_percent)).normalize().as_tuple().exponent < -2:
            raise ValueError("Score must have at most two decimal places")


@dataclass(frozen=True, kw_only=True)
class AssessmentResultView(AssessmentResultDraft):
    """Active assessment result returned by a service."""

    result_id: int
    topic_id: int

    def __post_init__(self) -> None:
        super().__post_init__()
        _integer(self.topic_id, "topic ID", 1)
        _integer(self.result_id, "result ID", 1)


@dataclass(frozen=True, kw_only=True)
class SessionDraft:
    """Local date and duration for a planned session."""

    scheduled_date: date
    planned_minutes: int

    def __post_init__(self) -> None:
        if type(self.scheduled_date) is not date:
            raise ValueError("Expected a local session date")
        _integer(self.planned_minutes, "planned minutes", 1, 1440)


@dataclass(frozen=True, kw_only=True)
class StudySessionView(SessionDraft):
    """Current study-session record with a UTC timestamp for terminal outcomes."""

    session_id: int
    topic_id: int
    status: SessionStatus = SessionStatus.PLANNED
    actual_minutes: int | None = None
    outcome_at: datetime | None = None
    rescheduled_from_id: int | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        _integer(self.session_id, "session ID", 1)
        _integer(self.topic_id, "topic ID", 1)
        if self.rescheduled_from_id is not None:
            _integer(self.rescheduled_from_id, "previous session ID", 1)
        if not isinstance(self.status, SessionStatus):
            raise ValueError("Expected a SessionStatus")
        terminal = self.status in (SessionStatus.COMPLETED, SessionStatus.MISSED)
        if terminal != (self.outcome_at is not None):
            raise ValueError("Only terminal sessions carry an outcome timestamp")
        if self.outcome_at is not None and self.outcome_at.utcoffset() != timedelta(0):
            raise ValueError("Outcome timestamp must be UTC")
        if self.actual_minutes is not None or self.status == SessionStatus.COMPLETED:
            _integer(self.actual_minutes, "actual minutes", 1, 1440)

    def is_overdue(self, as_of: date) -> bool:
        """Determine overdue status for an explicit local day."""
        return self.status == SessionStatus.PLANNED and self.scheduled_date < as_of


@dataclass(frozen=True)
class PreferencesView:
    """Editable study defaults and theme."""

    daily_budget_minutes: int = 120
    theme: Literal["system", "light", "dark"] = "system"

    def __post_init__(self) -> None:
        _integer(self.daily_budget_minutes, "daily budget", 0, 1440)
        if self.theme not in ("system", "light", "dark"):
            raise ValueError("Unknown theme")


@dataclass(frozen=True)
class RankedTopic:
    """Frontend recommendation in engine order with display-scale priority."""

    topic_id: int
    course_id: int
    course_name: str
    topic_title: str
    difficulty: int
    mastery_percent: float | None
    risk_level: LearningRisk
    priority_percent: float
    rank: int
    days_until_assessment: int | None
    review_urgency: float
    last_session_missed: bool
    explanation: str


@dataclass(frozen=True)
class PlanAllocation:
    """Positive allocation for one eligible topic."""

    topic_id: int
    topic_title: str
    allocated_minutes: int
    priority_percent: float
    explanation: str


@dataclass(frozen=True)
class PlanPreview:
    """Read-only proposal carrying the reference supplied by its calling service."""

    preview_ref: str
    as_of_date: date
    plan_date: date
    budget_minutes: int
    reserved_minutes: int
    available_minutes: int
    allocated_minutes: int
    unallocated_minutes: int
    allocations: tuple[PlanAllocation, ...]


@dataclass(frozen=True)
class PlanSaveResult:
    """Saved sessions (including their IDs) and total new minutes."""

    sessions: tuple[StudySessionView, ...]
    allocated_minutes: int


@dataclass(frozen=True)
class DashboardSummary:
    """Counts and learning statistics derived from active academic records."""

    course_count: int
    topic_count: int
    assessed_topic_count: int
    unassessed_topic_count: int
    on_track_topic_count: int
    high_risk_topic_count: int
    average_mastery_percent: float | None
    completed_study_minutes: int
    planned_session_count: int
    in_progress_session_count: int
    completed_session_count: int
    missed_session_count: int
    overdue_session_count: int


@dataclass(frozen=True)
class Saved[T]:
    """A successful mutation and any persistent undo reference."""

    record: T
    undo_id: int | None = None


@dataclass(frozen=True)
class DeleteReceipt:
    """Result of an undoable academic deletion."""

    record_id: int
    undo_id: int


@dataclass(frozen=True)
class UndoSummary:
    """Display information for an available undo action."""

    undo_id: int
    action_label: str
    record_label: str
    performed_at: datetime


@dataclass(frozen=True)
class UndoReceipt:
    """IDs affected by a successful undo, grouped by entity type."""

    undo_id: int
    affected_ids: dict[str, tuple[int, ...]]
