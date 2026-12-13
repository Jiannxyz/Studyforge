"""Deterministic topic ranking using provisional, uncalibrated study-planning rules."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from ml.contracts import LearningRisk as LearningRisk
from ml.contracts import RiskPrediction
from services.academic_contracts import ActivityRecommendation, MasteryState, StudyActivity

REVIEW_INTERVAL_DAYS = 7


def _in_range(value: object, maximum: int) -> bool:
    return type(value) in (int, float) and 0 <= value <= maximum


@dataclass(frozen=True)
class TopicInput:
    """One topic's evidence. Review urgency excludes the last-session adjustment."""

    topic_id: str
    difficulty: int
    scores: tuple[float, ...]
    days_remaining: int | None
    review_urgency: float
    last_session_missed: bool = False
    prediction: RiskPrediction | None = None
    days_since_review: int | None = None
    has_completed_study: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.topic_id, str) or not self.topic_id.strip():
            raise ValueError("topic_id must be a nonblank string")
        if type(self.difficulty) is not int or not 1 <= self.difficulty <= 5:
            raise ValueError("difficulty must be an integer from 1 to 5")
        if not isinstance(self.scores, tuple) or not all(_in_range(s, 100) for s in self.scores):
            raise ValueError("scores must be a tuple of finite percentages from 0 to 100")
        if self.days_remaining is not None and type(self.days_remaining) is not int:
            raise ValueError("days_remaining must be a whole number or None")
        if not _in_range(self.review_urgency, 1):
            raise ValueError("review_urgency must be a finite number from 0 to 1")
        if type(self.last_session_missed) is not bool:
            raise ValueError("last_session_missed must be a boolean")
        if self.days_since_review is not None and (
            type(self.days_since_review) is not int or self.days_since_review < 0
        ):
            raise ValueError("days_since_review must be a nonnegative whole number or None")
        if type(self.has_completed_study) is not bool:
            raise ValueError("has_completed_study must be a boolean")


@dataclass(frozen=True)
class TopicRecommendation:
    """A topic's assessed mastery, provisional risk, normalized priority and rationale."""

    topic_id: str
    mastery_percent: float | None
    risk: LearningRisk
    priority: float
    explanation: str
    mastery_state: MasteryState
    activity: ActivityRecommendation


def _mastery_state(mastery: Fraction | None, has_completed_study: bool) -> MasteryState:
    if mastery is None:
        return MasteryState.LEARNING if has_completed_study else MasteryState.NOT_STARTED
    if mastery < 60:
        return MasteryState.WEAK
    if mastery < 80:
        return MasteryState.DEVELOPING
    return MasteryState.MASTERED


def _activity(
    topic: TopicInput, mastery: MasteryState, risk: LearningRisk
) -> ActivityRecommendation:
    if mastery == MasteryState.NOT_STARTED:
        reason = "Begin with the key ideas before testing recall."
        if topic.last_session_missed:
            reason = "Use this block to make up the missed initial study session."
        return ActivityRecommendation(StudyActivity.CONCEPT_REVIEW, reason)

    elapsed = topic.days_since_review
    due = elapsed is not None and elapsed >= REVIEW_INTERVAL_DAYS
    if due:
        timing = f"Review is due: {elapsed} days since the last assessment or completed session."
        if topic.last_session_missed:
            timing += " The latest session was missed."
    elif topic.last_session_missed:
        timing = "The latest session was missed. Use this block to revisit the topic."
    else:
        timing = ""

    if mastery in (MasteryState.WEAK, MasteryState.LEARNING) or risk == LearningRisk.HIGH:
        reason = timing or "Test what you can recall and use the results to identify gaps."
        return ActivityRecommendation(StudyActivity.RETRIEVAL_PRACTICE, reason)
    if due:
        return ActivityRecommendation(StudyActivity.DISTRIBUTED_REVIEW, timing)
    if topic.last_session_missed:
        return ActivityRecommendation(StudyActivity.RETRIEVAL_PRACTICE, timing)
    return ActivityRecommendation(
        StudyActivity.CONCEPT_REVIEW, "Reinforce the key ideas while the last review is recent."
    )


def _recommend(topic: TopicInput) -> TopicRecommendation:
    mastery = None
    risk = LearningRisk.MODERATE
    gap = Fraction(1, 2)
    evidence = "Not yet assessed. Moderate Risk is provisional because there are no scores."
    if topic.scores:
        # Treat the supplied decimal percentages as equally weighted observations.
        mastery = sum(Fraction(str(score)) for score in topic.scores) / len(topic.scores)
        gap = 1 - mastery / 100
        if mastery < 60:
            risk = LearningRisk.HIGH
        elif mastery >= 80:
            risk = LearningRisk.ON_TRACK
        evidence = f"Mean mastery {float(mastery):g}% from {len(topic.scores)} score(s)."

    days = topic.days_remaining
    deadline = Fraction(14 - min(14, max(0, days)), 14) if days is not None else 0
    review = Fraction(str(topic.review_urgency))
    if topic.last_session_missed:
        review = min(1, review + Fraction(1, 4))
    factors = {
        "knowledge gap": 40 * gap,
        "deadline urgency": 30 * deadline,
        "difficulty": 15 * Fraction(topic.difficulty - 1, 4),
        "review need": 15 * review,
    }
    priority = sum(factors.values()) / 100
    timing = "No assessment deadline set." if days is None else f"Days to assessment: {days}."
    explanation = f"{evidence} {timing} Difficulty: {topic.difficulty}/5."
    if topic.last_session_missed:
        explanation += " Review need includes the missed session (capped at 1)."
    if priority:
        strongest = max(factors.values())
        drivers = ", ".join(name for name, weight in factors.items() if weight == strongest)
        explanation += f" Largest contribution: {drivers}."
    else:
        explanation += " All four priority factors are zero."
    if topic.prediction is not None and (predicted := topic.prediction.category) is not None:
        risk = predicted
        priority = 0.85 * float(priority) + 0.15 * topic.prediction.expected_risk
        explanation += f" Trained model estimates {risk.value}; model risk weighs 15%."

    mastery_state = _mastery_state(mastery, topic.has_completed_study)
    return TopicRecommendation(
        topic.topic_id,
        float(mastery) if mastery is not None else None,
        risk,
        float(priority),
        explanation,
        mastery_state,
        _activity(topic, mastery_state, risk),
    )


def rank_topics(topics: Iterable[TopicInput]) -> list[TopicRecommendation]:
    """Order by descending priority, breaking ties by ascending case-sensitive topic ID.

    The provisional weights are 40% knowledge gap, 30% deadline urgency over 14 days,
    15% difficulty and 15% review need. These priorities are relative planning weights.
    With a model estimate, the four factors retain their relative weights at 85% of
    priority and expected risk supplies 15%. Fallback risk uses the mastery thresholds
    of 60 and 80. Unknown mastery uses a neutral 0.5 gap.
    """
    if not isinstance(topics, Iterable) or isinstance(topics, (str, bytes)):
        raise ValueError("topics must be an iterable of TopicInput records")
    seen = set()
    ranked = []
    for topic in topics:
        if not isinstance(topic, TopicInput):
            raise ValueError("each topic must be a TopicInput record")
        if topic.topic_id in seen:
            raise ValueError(f"Duplicate topic ID: {topic.topic_id}")
        seen.add(topic.topic_id)
        ranked.append(_recommend(topic))
    return sorted(ranked, key=lambda item: (-item.priority, item.topic_id))
