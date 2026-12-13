"""Pure projections of an active academic snapshot supplied by the application service."""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, tzinfo
from statistics import mean

from ml.contracts import RiskPrediction
from services import learning_engine
from services.academic_contracts import (
    AssessmentResultView,
    CourseView,
    DashboardSummary,
    DashboardView,
    PlanAllocation,
    PlanPreview,
    PreferencesView,
    RankedTopic,
    SessionStatus,
    StudySessionView,
    TopicRecord,
)
from services.learning_engine import REVIEW_INTERVAL_DAYS, LearningRisk, TopicInput
from services.scheduler import plan_study


@dataclass(frozen=True)
class AcademicSnapshot:
    """Active records supplied together as of one local day, with complete session scope."""

    as_of_date: date
    local_zone: tzinfo
    courses: tuple[CourseView, ...]
    topics: tuple[TopicRecord, ...]
    results: tuple[AssessmentResultView, ...]
    sessions: tuple[StudySessionView, ...]
    risk_predictions: tuple[tuple[int, RiskPrediction], ...] = ()

    def __post_init__(self) -> None:
        if type(self.as_of_date) is not date or not isinstance(self.local_zone, tzinfo):
            raise ValueError("Supply a local calendar date and time zone")
        course_ids = {course.course_id for course in self.courses}
        topic_ids = {topic.topic_id for topic in self.topics}
        if len(course_ids) != len(self.courses) or len(topic_ids) != len(self.topics):
            raise ValueError("Repeated course or topic")
        if len({r.result_id for r in self.results}) != len(self.results):
            raise ValueError("Repeated assessment result")
        if len({s.session_id for s in self.sessions}) != len(self.sessions):
            raise ValueError("Repeated session")
        if any(t.course_id not in course_ids for t in self.topics):
            raise ValueError("Missing parent course")
        if any(r.topic_id not in topic_ids for r in self.results):
            raise ValueError("Missing assessment topic")
        if any(s.topic_id not in topic_ids for s in self.sessions):
            raise ValueError("Missing session topic")


def _active_results(snapshot: AcademicSnapshot) -> Iterable[AssessmentResultView]:
    for result in sorted(snapshot.results, key=lambda row: (row.attempted_on, row.result_id)):
        if result.attempted_on <= snapshot.as_of_date:
            yield result


def with_risk_predictions(
    snapshot: AcademicSnapshot, estimate: Callable[[Sequence[float]], RiskPrediction]
) -> AcademicSnapshot:
    """Attach estimates using only results available on the snapshot's as-of date."""
    scores = defaultdict(list)
    for result in _active_results(snapshot):
        scores[result.topic_id].append(result.score_percent)
    predictions = tuple(
        (topic.topic_id, estimate(scores[topic.topic_id])) for topic in snapshot.topics
    )
    return replace(snapshot, risk_predictions=predictions)


def _engine_inputs(snapshot: AcademicSnapshot, reference: date) -> dict[int, TopicInput]:
    predictions = dict(snapshot.risk_predictions)
    scores = defaultdict(list)
    reviews = defaultdict(list)
    latest = {}
    completed = set()
    for result in _active_results(snapshot):
        scores[result.topic_id].append(result.score_percent)
        reviews[result.topic_id].append(result.attempted_on)
    for session in snapshot.sessions:
        if session.outcome_at is None:
            continue
        day = session.outcome_at.astimezone(snapshot.local_zone).date()
        if day > snapshot.as_of_date:
            continue
        if session.status == SessionStatus.COMPLETED:
            reviews[session.topic_id].append(day)
            completed.add(session.topic_id)
        previous = latest.get(session.topic_id)
        if previous is None or (session.outcome_at, session.session_id) > (
            previous.outcome_at,
            previous.session_id,
        ):
            latest[session.topic_id] = session

    inputs = {}
    for topic in snapshot.topics:
        last_review = max(reviews[topic.topic_id], default=None)
        elapsed = (reference - last_review).days if last_review is not None else None
        urgency = 1.0 if elapsed is None else min(1.0, elapsed / REVIEW_INTERVAL_DAYS)
        last = latest.get(topic.topic_id)
        topic_scores = tuple(scores[topic.topic_id])
        inputs[topic.topic_id] = TopicInput(
            str(topic.topic_id),
            topic.difficulty,
            topic_scores,
            (topic.next_assessment_on - reference).days if topic.next_assessment_on else None,
            urgency,
            last is not None and last.status == SessionStatus.MISSED,
            predictions.get(topic.topic_id),
            days_since_review=elapsed,
            has_completed_study=topic.topic_id in completed,
        )
    return inputs


def rank_topics(snapshot: AcademicSnapshot, course_id: int | None = None) -> list[RankedTopic]:
    """Rank from the captured as-of date, optionally within one course."""
    courses = {c.course_id: c.name for c in snapshot.courses}
    if course_id is not None and course_id not in courses:
        raise LookupError("Course unavailable")
    topics = {t.topic_id: t for t in snapshot.topics if course_id in (None, t.course_id)}
    inputs = _engine_inputs(snapshot, snapshot.as_of_date)
    recommendations = learning_engine.rank_topics(inputs[key] for key in topics)
    rows = []
    for rank, rec in enumerate(recommendations, start=1):
        key = int(rec.topic_id)
        evidence, topic = inputs[key], topics[key]
        rows.append(
            RankedTopic(
                key,
                topic.course_id,
                courses[topic.course_id],
                topic.title,
                topic.difficulty,
                rec.mastery_percent,
                rec.risk,
                rec.priority * 100,
                rank,
                evidence.days_remaining,
                evidence.review_urgency,
                evidence.last_session_missed,
                rec.explanation,
                evidence.prediction,
                rec.mastery_state,
                rec.activity,
            )
        )
    return rows


def _study_capacity(
    snapshot: AcademicSnapshot, plan_date: date, budget_minutes: int
) -> tuple[int, int, set[int]]:
    reserved = 0
    occupied = set()
    for session in snapshot.sessions:
        if session.scheduled_date != plan_date:
            continue
        if session.status in (SessionStatus.PLANNED, SessionStatus.IN_PROGRESS):
            reserved += session.planned_minutes
            occupied.add(session.topic_id)
        elif session.status == SessionStatus.COMPLETED:
            if session.outcome_at.astimezone(snapshot.local_zone).date() <= snapshot.as_of_date:
                reserved += session.actual_minutes

    return reserved, max(0, budget_minutes - reserved), occupied


def preview_plan(
    snapshot: AcademicSnapshot, plan_date: date, budget_minutes: int, *, preview_ref: str
) -> PlanPreview:
    """Project deadline and review urgency to plan_date using evidence known as of the snapshot."""
    if type(plan_date) is not date or plan_date < snapshot.as_of_date:
        raise ValueError("Plan date must be today or later")
    if type(budget_minutes) is not int or not 0 <= budget_minutes <= 1440:
        raise ValueError("Budget must be a whole number from 0 to 1440")
    if not isinstance(preview_ref, str) or not preview_ref.strip():
        raise ValueError("A service-issued preview reference is required")

    reserved, available, occupied = _study_capacity(snapshot, plan_date, budget_minutes)
    inputs = _engine_inputs(snapshot, plan_date)
    shares = plan_study((item for key, item in inputs.items() if key not in occupied), available)
    titles = {t.topic_id: t.title for t in snapshot.topics}
    allocations = []
    for share in shares:
        if share.minutes:
            rec = share.recommendation
            key = int(rec.topic_id)
            allocations.append(
                PlanAllocation(
                    key,
                    titles[key],
                    share.minutes,
                    100 * rec.priority,
                    rec.explanation,
                    activity=rec.activity,
                )
            )
    allocated = sum(row.allocated_minutes for row in allocations)
    return PlanPreview(
        preview_ref,
        snapshot.as_of_date,
        plan_date,
        budget_minutes,
        reserved,
        available,
        allocated,
        available - allocated,
        tuple(allocations),
    )


def dashboard_summary(snapshot: AcademicSnapshot) -> DashboardSummary:
    """Summarize topic-weighted mastery and session activity as of the captured day."""
    return _summarize_dashboard(snapshot, rank_topics(snapshot))


def dashboard_view(snapshot: AcademicSnapshot, preferences: PreferencesView) -> DashboardView:
    """Build the dashboard from active records and confirmed preferences supplied by the service."""
    ranked = rank_topics(snapshot)
    budget = preferences.daily_budget_minutes
    reserved, available, _ = _study_capacity(snapshot, snapshot.as_of_date, budget)
    return DashboardView(
        as_of_date=snapshot.as_of_date,
        summary=_summarize_dashboard(snapshot, ranked),
        ranked_topics=tuple(ranked),
        daily_budget_minutes=budget,
        reserved_minutes=reserved,
        available_minutes=available,
    )


def _summarize_dashboard(snapshot: AcademicSnapshot, ranked: list[RankedTopic]) -> DashboardSummary:
    assessed = [r for r in ranked if r.mastery_percent is not None]
    counts = Counter()
    completed_minutes = overdue = 0
    for session in snapshot.sessions:
        if session.outcome_at and (
            session.outcome_at.astimezone(snapshot.local_zone).date() > snapshot.as_of_date
        ):
            continue
        counts[session.status] += 1
        overdue += session.is_overdue(snapshot.as_of_date)
        if session.status == SessionStatus.COMPLETED:
            completed_minutes += session.actual_minutes
    return DashboardSummary(
        course_count=len(snapshot.courses),
        topic_count=len(ranked),
        assessed_topic_count=len(assessed),
        unassessed_topic_count=len(ranked) - len(assessed),
        on_track_topic_count=sum(r.risk_level == LearningRisk.ON_TRACK for r in assessed),
        high_risk_topic_count=sum(r.risk_level == LearningRisk.HIGH for r in assessed),
        average_mastery_percent=mean(r.mastery_percent for r in assessed) if assessed else None,
        completed_study_minutes=completed_minutes,
        planned_session_count=counts[SessionStatus.PLANNED],
        in_progress_session_count=counts[SessionStatus.IN_PROGRESS],
        completed_session_count=counts[SessionStatus.COMPLETED],
        missed_session_count=counts[SessionStatus.MISSED],
        overdue_session_count=overdue,
    )
