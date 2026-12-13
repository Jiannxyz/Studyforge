"""Business data exchanged by academic services. Records represent active service results."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from ml.contracts import LearningRisk, RiskPrediction
from services.application_errors import ValidationError


def _integer(value: int, label: str, lower: int, upper: int | None = None) -> None:
    if type(value) is not int or value < lower or (upper is not None and value > upper):
        bounds = f"from {lower} to {upper}" if upper is not None else f"of at least {lower}"
        raise ValidationError(f"Enter a whole number {bounds} for {label}.")


def _text(value: str, limit: int, label: str) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValidationError(f"Enter {label} with 1 to {limit} characters.")
    return value.strip()


def validate_actual_minutes(value: int | None, *, required: bool) -> None:
    """Validate the supplied study duration and require it on completion."""
    if value is not None:
        _integer(value, "actual study minutes", 1, 1440)
    elif required:
        raise ValidationError("Enter actual study minutes to complete the session.")


class SessionStatus(StrEnum):
    """Academic study-session workflow states."""

    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    MISSED = "missed"


class MasteryState(StrEnum):
    """A topic's progress classification from its current learning evidence."""

    NOT_STARTED = "Not Started"
    LEARNING = "Learning"
    WEAK = "Weak"
    DEVELOPING = "Developing"
    MASTERED = "Mastered"


class StudyActivity(StrEnum):
    """The suggested use of a topic's allocated study time."""

    CONCEPT_REVIEW = "Concept review"
    RETRIEVAL_PRACTICE = "Retrieval practice"
    DISTRIBUTED_REVIEW = "Distributed review"


@dataclass(frozen=True)
class ActivityRecommendation:
    """A study activity and the evidence supporting its selection."""

    kind: StudyActivity
    reason: str


@dataclass(frozen=True, kw_only=True)
class CourseDraft:
    """Editable course information."""

    code: str
    name: str
    description: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", _text(self.code, 20, "a course code"))
        object.__setattr__(self, "name", _text(self.name, 100, "a course name"))
        if not isinstance(self.description, str) or len(self.description) > 500:
            raise ValidationError("Enter a course description of up to 500 characters.")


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
        object.__setattr__(self, "title", _text(self.title, 120, "a topic title"))
        _integer(self.difficulty, "difficulty", 1, 5)
        if self.next_assessment_on is not None and type(self.next_assessment_on) is not date:
            raise ValidationError("Choose a local calendar date for the assessment.")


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
    prediction: RiskPrediction | None = None
    mastery_state: MasteryState | None = None


@dataclass(frozen=True, kw_only=True)
class AssessmentResultDraft:
    """One assessment attempt or a correction to that attempt."""

    assessment_name: str
    attempted_on: date
    score_percent: float
    attempt_no: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "assessment_name", _text(self.assessment_name, 120, "an assessment name")
        )
        _integer(self.attempt_no, "attempt number", 1)
        if type(self.attempted_on) is not date:
            raise ValidationError("Choose a local calendar date for the attempt.")
        if type(self.score_percent) not in (int, float) or not 0 <= self.score_percent <= 100:
            raise ValidationError("Score must be a finite percentage from 0 to 100.")
        if Decimal(str(self.score_percent)).normalize().as_tuple().exponent < -2:
            raise ValidationError("Score must have at most two decimal places.")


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
            raise ValidationError("Choose a local calendar date for the study session.")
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
            raise ValidationError("Choose a valid study-session status.")
        terminal = self.status in (SessionStatus.COMPLETED, SessionStatus.MISSED)
        if terminal and self.outcome_at is None:
            raise ValidationError("Completed and missed sessions require an outcome timestamp.")
        if self.outcome_at is not None:
            if not terminal:
                raise ValidationError(
                    "Only completed or missed sessions have an outcome timestamp."
                )
            if not isinstance(
                self.outcome_at, datetime
            ) or self.outcome_at.utcoffset() != timedelta(0):
                raise ValidationError("The outcome timestamp must be a timezone-aware UTC time.")
        validate_actual_minutes(
            self.actual_minutes, required=self.status == SessionStatus.COMPLETED
        )

    def is_overdue(self, as_of: date) -> bool:
        """Determine overdue status for an explicit local day."""
        return self.status == SessionStatus.PLANNED and self.scheduled_date < as_of


Theme = Literal["system", "light", "dark"]


@dataclass(frozen=True)
class PreferencesInput:
    """Editable study defaults and theme."""

    daily_budget_minutes: int = 120
    theme: Theme = "system"

    def __post_init__(self) -> None:
        _integer(self.daily_budget_minutes, "daily budget", 0, 1440)
        if self.theme not in ("system", "light", "dark"):
            raise ValidationError("Choose the system, light, or dark theme.")


@dataclass(frozen=True)
class PreferencesView(PreferencesInput):
    """Confirmed settings for display and application planning."""


@dataclass(frozen=True, kw_only=True)
class StudyPreferences(PreferencesInput):
    """Persisted preference values keyed by an account ID in the data layer."""

    owner_id: int

    def __post_init__(self) -> None:
        super().__post_init__()
        _integer(self.owner_id, "preference owner ID", 1)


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
    prediction: RiskPrediction | None = None
    mastery_state: MasteryState | None = None
    activity: ActivityRecommendation | None = None


@dataclass(frozen=True)
class PlanAllocation:
    """Positive allocation for one eligible topic."""

    topic_id: int
    topic_title: str
    allocated_minutes: int
    priority_percent: float
    explanation: str
    activity: ActivityRecommendation | None = None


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
class AssignedLearnerView:
    """Learner selector returned to the adviser explicitly assigned to them."""

    learner_id: int
    username: str


@dataclass(frozen=True)
class SubmittedAllocation:
    """Immutable study-session allocation as submitted for review."""

    session_id: int
    planned_minutes: int


@dataclass(frozen=True)
class PlanSubmissionView:
    """Submission state and the allocation snapshot available to its author or adviser."""

    submission_id: int
    author_id: int
    plan_date: date
    submitted_at: datetime
    allocations: tuple[SubmittedAllocation, ...]
    reviewer_id: int | None
    reviewed_at: datetime | None
    decision: str | None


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

    @property
    def moderate_risk_topic_count(self) -> int:
        """Derive the moderate-risk total among assessed topics."""
        return self.assessed_topic_count - self.on_track_topic_count - self.high_risk_topic_count


@dataclass(frozen=True)
class DashboardView:
    """Dashboard figures and recommendations from one academic snapshot."""

    as_of_date: date
    summary: DashboardSummary
    ranked_topics: tuple[RankedTopic, ...]
    daily_budget_minutes: int
    reserved_minutes: int
    available_minutes: int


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


class UndoEntity(StrEnum):
    """Academic record keys used in an undo receipt's affected ID groups."""

    COURSE = "course"
    TOPIC = "topic"
    ASSESSMENT_RESULT = "assessment_result"
    STUDY_SESSION = "study_session"


@dataclass(frozen=True)
class UndoReceipt:
    """IDs affected by a successful undo, grouped by entity type."""

    undo_id: int
    affected_ids: dict[str, tuple[int, ...]]

    def affects(self, entity: UndoEntity, record_id: int | None = None) -> bool:
        """Check for changes to the entity group or to a specific record."""
        ids = self.affected_ids.get(entity, ())
        return bool(ids) if record_id is None else record_id in ids
