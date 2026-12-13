"""Production academic services using the existing repositories and planning adapter."""

import json
import secrets
import sqlite3
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from threading import Lock

from data.academic_mutations import AcademicMutations
from data.authorization_repository import AuthorizationRepository
from data.repositories import (
    AssessmentResultRepository,
    CourseRepository,
    PreferencesRepository,
    StudySessionRepository,
    TopicRepository,
)
from ml.predictor import estimate_risk
from security.authorization import AuthorizationDenied
from security.protected_operations import ProtectedOperations
from services.academic_contracts import (
    AssessmentResultDraft,
    AssessmentResultView,
    AssignedLearnerView,
    CourseDraft,
    CourseView,
    DashboardSummary,
    DashboardView,
    DeleteReceipt,
    PlanPreview,
    PlanSaveResult,
    PlanSubmissionView,
    PreferencesInput,
    PreferencesView,
    RankedTopic,
    Saved,
    SessionDraft,
    SessionStatus,
    StudySessionView,
    Theme,
    TopicDraft,
    TopicRecord,
    TopicView,
    UndoEntity,
    UndoReceipt,
    UndoSummary,
)
from services.application_errors import (
    ConflictError,
    NotFoundError,
    StalePlanError,
    ValidationError,
)
from services.planning_adapter import (
    AcademicSnapshot,
    dashboard_summary,
    dashboard_view,
    preview_plan,
    rank_topics,
    with_risk_predictions,
)


def _present(record):
    """Return an existing record or raise the shared missing-record error."""
    if record is None:
        raise NotFoundError("This record is unavailable.")
    return record


def _snapshot(connection: sqlite3.Connection, actor: int, now: datetime) -> AcademicSnapshot:
    """Load the actor's academic records and enrich the snapshot with local risk estimates."""
    courses = CourseRepository(connection).list(
        AuthorizationRepository(connection).course_ids(actor)
    )
    topics_repo = TopicRepository(connection)
    assessments = AssessmentResultRepository(connection)
    sessions = StudySessionRepository(connection)
    topics = tuple(topic for course in courses for topic in topics_repo.list(course.course_id))
    snapshot = AcademicSnapshot(
        now.date(),
        now.tzinfo,
        tuple(courses),
        topics,
        tuple(result for topic in topics for result in assessments.list(topic.topic_id)),
        tuple(session for topic in topics for session in sessions.list(topic.topic_id)),
    )
    return with_risk_predictions(snapshot, estimate_risk)


def _preferences(connection: sqlite3.Connection, actor: int) -> PreferencesView:
    """Return the actor's confirmed settings or the application defaults."""
    stored = PreferencesRepository(connection).get(actor)
    return (
        PreferencesView(stored.daily_budget_minutes, stored.theme) if stored else PreferencesView()
    )


def _store_preferences(
    connection: sqlite3.Connection, actor: int, data: PreferencesInput
) -> PreferencesView:
    stored = PreferencesRepository(connection).save(actor, data)
    return PreferencesView(stored.daily_budget_minutes, stored.theme)


def _topic_view(topic: TopicRecord, ranked: RankedTopic) -> TopicView:
    """Attach derived learning metrics to a stored topic record."""
    return TopicView(
        **asdict(topic),
        mastery_percent=ranked.mastery_percent,
        risk_level=ranked.risk_level,
        prediction=ranked.prediction,
        mastery_state=ranked.mastery_state,
    )


def _preview_digest(preview: PlanPreview) -> str:
    """Fingerprint the preview fields for receipt and freshness checks."""
    value = json.dumps(asdict(preview), default=str, sort_keys=True, separators=(",", ":"))
    return sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class _PreviewInputs:
    preview: PlanPreview
    snapshot: AcademicSnapshot
    daily_budget_minutes: int


class AcademicServices:
    """Implement the seven workspace service ports for one protected session."""

    def __init__(self, access: ProtectedOperations) -> None:
        """Bind the workspace ports to a protected session and retain its plan previews."""
        self._access = access
        self._previews: dict[str, _PreviewInputs] = {}
        self._preview_lock = Lock()

    def list_courses(self, search: str = "") -> list[CourseView]:
        """Return active courses visible to the session, optionally searched by code or name."""
        return self._access.run(
            "course:read",
            lambda c, actor: CourseRepository(c).list(
                AuthorizationRepository(c).course_ids(actor), search
            ),
        )

    def get_course(self, course_id: int) -> CourseView:
        """Return one active course after verifying the session can read its record."""
        return self._access.run(
            "course:read",
            lambda c, _: _present(CourseRepository(c).get(course_id)),
            scope=("course", course_id),
        )

    def create_course(self, draft: CourseDraft) -> Saved[CourseView]:
        """Save a course for the session's account and return the saved record."""
        return self._access.run(
            "course:write",
            lambda c, actor: Saved(CourseRepository(c).create(actor, draft)),
            write=True,
            action="course.create",
        )

    def update_course(self, course_id: int, draft: CourseDraft) -> Saved[CourseView]:
        """Save validated changes to an owned course and return its updated record."""
        return self._access.run(
            "course:write",
            lambda c, _: Saved(_present(CourseRepository(c).update(course_id, draft))),
            write=True,
            scope=("course", course_id),
            action="course.update",
        )

    def delete_course(self, course_id: int) -> DeleteReceipt:
        """Archive an eligible course and return its persistent undo reference."""
        return self._delete(UndoEntity.COURSE, "course:write", course_id, "name")

    def list_topics(self, course_id: int, search: str = "") -> list[TopicView]:
        """Return matching topics in an accessible course with their current learning metrics."""

        def load(connection, actor):
            """Read matching topics and compute their metrics in the same academic snapshot."""
            snapshot = _snapshot(connection, actor, datetime.now().astimezone())
            ranked = {row.topic_id: row for row in rank_topics(snapshot, course_id)}
            return [
                _topic_view(topic, ranked[topic.topic_id])
                for topic in TopicRepository(connection).list(course_id, search)
            ]

        return self._access.run("topic:read", load, scope=("course", course_id))

    def get_topic(self, topic_id: int) -> TopicView:
        """Read an accessible topic with its derived mastery and risk information."""
        return self._access.run(
            "topic:read",
            lambda c, actor: self._read_topic(c, actor, topic_id),
            scope=("topic", topic_id),
        )

    def _read_topic(self, connection, actor, topic_id):
        """Combine an active topic with ranking data from the same authorized snapshot."""
        record = _present(TopicRepository(connection).get(topic_id))
        snapshot = _snapshot(connection, actor, datetime.now().astimezone())
        ranked = next(
            row for row in rank_topics(snapshot, record.course_id) if row.topic_id == topic_id
        )
        return _topic_view(record, ranked)

    def create_topic(self, course_id: int, draft: TopicDraft) -> Saved[TopicView]:
        """Create a topic in an authorized course and return its derived detail."""

        def create(connection, actor):
            """Save an authorized topic and return its derived detail."""
            created = TopicRepository(connection).create(course_id, draft)
            return Saved(self._read_topic(connection, actor, created.topic_id))

        return self._access.run(
            "topic:write", create, write=True, scope=("course", course_id), action="topic.create"
        )

    def update_topic(self, topic_id: int, draft: TopicDraft) -> Saved[TopicView]:
        """Save editable fields for an authorized topic and return the updated detail."""

        def update(connection, actor):
            """Apply a stored topic update and refresh its derived detail."""
            _present(TopicRepository(connection).update(topic_id, draft))
            return Saved(self._read_topic(connection, actor, topic_id))

        return self._access.run(
            "topic:write", update, write=True, scope=("topic", topic_id), action="topic.update"
        )

    def delete_topic(self, topic_id: int) -> DeleteReceipt:
        """Archive an eligible topic and return its persistent undo reference."""
        return self._delete(UndoEntity.TOPIC, "topic:write", topic_id, "title")

    def list_assessment_results(
        self, topic_id: int, search: str = ""
    ) -> list[AssessmentResultView]:
        """Return accessible attempts for a topic, optionally filtered by assessment name."""
        return self._access.run(
            "assessment:read",
            lambda c, _: AssessmentResultRepository(c).list(topic_id, search),
            scope=("topic", topic_id),
        )

    def get_assessment_result(self, result_id: int) -> AssessmentResultView:
        """Read an active assessment attempt after the record-scope check."""
        return self._access.run(
            "assessment:read",
            lambda c, _: _present(AssessmentResultRepository(c).get(result_id)),
            scope=("assessment_result", result_id),
        )

    def record_assessment_result(
        self, topic_id: int, draft: AssessmentResultDraft
    ) -> Saved[AssessmentResultView]:
        """Save a valid attempt for an owned topic and return the stored result."""
        return self._access.run(
            "assessment:write",
            lambda c, _: Saved(
                AssessmentResultRepository(c).create(topic_id, draft, as_of=date.today())
            ),
            write=True,
            scope=("topic", topic_id),
            action="assessment.record",
        )

    def update_assessment_result(
        self, result_id: int, draft: AssessmentResultDraft
    ) -> Saved[AssessmentResultView]:
        """Save a correction to an authorized assessment attempt and return the result."""
        return self._access.run(
            "assessment:write",
            lambda c, _: Saved(
                _present(AssessmentResultRepository(c).update(result_id, draft, as_of=date.today()))
            ),
            write=True,
            scope=("assessment_result", result_id),
            action="assessment.update",
        )

    def record_retake(
        self, result_id: int, attempted_on: date, score_percent: float
    ) -> Saved[AssessmentResultView]:
        """Assign and save the next attempt within the existing write transaction."""
        return self._access.run(
            "assessment:write",
            lambda c, _: Saved(
                AssessmentResultRepository(c).create_retake(
                    result_id, attempted_on, score_percent, as_of=date.today()
                )
            ),
            write=True,
            scope=("assessment_result", result_id),
            action="assessment.record",
        )

    def delete_assessment_result(self, result_id: int) -> DeleteReceipt:
        """Archive a recorded attempt and return its persistent undo reference."""
        return self._delete(
            UndoEntity.ASSESSMENT_RESULT, "assessment:write", result_id, "assessment_name"
        )

    def rank_topics(self, course_id: int | None = None) -> list[RankedTopic]:
        """Return due-date and mastery-based recommendations for the authorized scope."""
        return self._access.run(
            "session:read",
            lambda c, actor: rank_topics(
                _snapshot(c, actor, datetime.now().astimezone()), course_id
            ),
            scope=("course", course_id) if course_id is not None else None,
        )

    def list_sessions(
        self,
        on_date: date | None = None,
        topic_id: int | None = None,
        status: SessionStatus | None = None,
    ) -> list[StudySessionView]:
        """List accessible sessions with optional date, topic, and status filters."""

        def load(connection, actor):
            """Read active sessions matching the supplied date, topic, and status."""
            repo = StudySessionRepository(connection)
            if topic_id is not None:
                return repo.list(topic_id, on_date=on_date, status=status)
            topic_repo = TopicRepository(connection)
            return sorted(
                (
                    session
                    for course in AuthorizationRepository(connection).course_ids(actor)
                    for topic in topic_repo.list(course)
                    for session in repo.list(topic.topic_id, on_date=on_date, status=status)
                ),
                key=lambda row: (row.scheduled_date, row.session_id),
            )

        return self._access.run(
            "session:read", load, scope=("topic", topic_id) if topic_id is not None else None
        )

    def get_session(self, session_id: int) -> StudySessionView:
        """Return an active study session after checking the record's scope."""
        return self._access.run(
            "session:read",
            lambda c, _: _present(StudySessionRepository(c).get(session_id)),
            scope=("study_session", session_id),
        )

    def create_session(self, topic_id: int, draft: SessionDraft) -> Saved[StudySessionView]:
        """Schedule a new session for an authorized topic and return the saved record."""
        return self._access.run(
            "session:write",
            lambda c, _: Saved(
                StudySessionRepository(c).create(topic_id, draft, as_of=date.today())
            ),
            write=True,
            scope=("topic", topic_id),
            action="session.create",
        )

    def reschedule_session(self, session_id: int, draft: SessionDraft) -> Saved[StudySessionView]:
        """Move or replace an eligible session and return its persistent undo reference."""

        def reschedule(connection, actor):
            """Move or replace a session and keep the corresponding undo snapshot."""
            now = datetime.now(UTC)
            mutations = AcademicMutations(connection)
            before = mutations.snapshot(UndoEntity.STUDY_SESSION, session_id)
            record = _present(
                StudySessionRepository(connection).reschedule(
                    session_id, draft, as_of=now.astimezone().date()
                )
            )
            moved = record.session_id == session_id
            undo_id = mutations.add_undo(
                actor,
                UndoEntity.STUDY_SESSION,
                record.session_id,
                "restore_session" if moved else "withdraw_replacement",
                f"Study session #{record.session_id}",
                before if moved else {},
                now,
            )
            return Saved(record, undo_id)

        return self._access.run(
            "session:write",
            reschedule,
            write=True,
            scope=("study_session", session_id),
            action="session.reschedule",
        )

    def change_session_status(
        self,
        session_id: int,
        status: SessionStatus,
        actual_minutes: int | None = None,
    ) -> Saved[StudySessionView]:
        """Apply an allowed status transition and store its undo reference."""

        def change(connection, actor):
            """Apply an eligible transition and persist the preceding state for undo."""
            now = datetime.now(UTC)
            mutations = AcademicMutations(connection)
            before = mutations.snapshot(UndoEntity.STUDY_SESSION, session_id)
            outcome = now if status in (SessionStatus.COMPLETED, SessionStatus.MISSED) else None
            record = _present(
                StudySessionRepository(connection).change_status(
                    session_id,
                    status,
                    actual_minutes=actual_minutes,
                    as_of=now.astimezone().date(),
                    outcome_at=outcome,
                )
            )
            undo_id = mutations.add_undo(
                actor,
                UndoEntity.STUDY_SESSION,
                session_id,
                "restore_session",
                f"Study session #{session_id}",
                before,
                now,
            )
            return Saved(record, undo_id)

        return self._access.run(
            "session:write",
            change,
            write=True,
            scope=("study_session", session_id),
            action="session.status",
        )

    def delete_session(self, session_id: int) -> DeleteReceipt:
        """Archive an eligible session and return its persistent undo reference."""
        return self._delete(UndoEntity.STUDY_SESSION, "session:write", session_id, "session_id")

    def get_preferences(self) -> PreferencesView:
        """Read study defaults for the current authorized account."""
        return self._access.run("preferences:read", _preferences)

    def save_preferences(self, data: PreferencesInput) -> PreferencesView:
        """Persist the current account's study defaults and return the confirmed values."""
        return self._access.run(
            "preferences:write",
            lambda connection, actor: _store_preferences(connection, actor, data),
            write=True,
            action="preferences.update",
        )

    def save_theme(self, theme: Theme) -> PreferencesView:
        """Save appearance using the budget read inside the same write transaction."""

        def save(connection: sqlite3.Connection, actor: int) -> PreferencesView:
            budget = _preferences(connection, actor).daily_budget_minutes
            return _store_preferences(connection, actor, PreferencesInput(budget, theme))

        return self._access.run("preferences:write", save, write=True, action="preferences.update")

    def get_dashboard(self) -> DashboardView:
        """Derive the current account's dashboard from academic records and preferences."""
        return self._access.run(
            "dashboard:read",
            lambda c, actor: dashboard_view(
                _snapshot(c, actor, datetime.now().astimezone()), _preferences(c, actor)
            ),
        )

    def preview_plan(self, plan_date: date, budget_minutes: int) -> PlanPreview:
        """Generate an unsaved plan for the supplied local date and minute budget."""
        token = secrets.token_urlsafe(24)

        def preview(connection, actor):
            """Build a planning preview from the current records and saved study budget."""
            snapshot = _snapshot(connection, actor, datetime.now().astimezone())
            try:
                result = preview_plan(snapshot, plan_date, budget_minutes, preview_ref=token)
            except ValueError as error:
                raise ValidationError(str(error)) from error
            return _PreviewInputs(
                result, snapshot, _preferences(connection, actor).daily_budget_minutes
            )

        result = self._access.run("session:read", preview)
        with self._preview_lock:
            if len(self._previews) >= 64:
                del self._previews[next(iter(self._previews))]
            self._previews[token] = result
        return result.preview

    def save_plan(self, preview: PlanPreview) -> PlanSaveResult:
        """Save a current authorized preview and return the scheduled sessions and undo receipt."""

        def save(connection, actor):
            """Validate freshness and save allocations within the protected transaction."""
            if not isinstance(preview, PlanPreview) or not isinstance(preview.preview_ref, str):
                raise StalePlanError("Generate a new study plan preview.")
            mutations = AcademicMutations(connection)
            stored = mutations.plan_receipt(actor, preview.preview_ref)
            if stored is not None:
                if stored[0] != _preview_digest(preview):
                    raise StalePlanError("Generate a new study plan preview.")
                rows = self._decode_receipt(stored[1], preview.plan_date)
                return PlanSaveResult(rows, sum(row.planned_minutes for row in rows))
            with self._preview_lock:
                original = self._previews.get(preview.preview_ref)
            now = datetime.now().astimezone()
            if original is None or original.preview != preview or not preview.allocations:
                raise StalePlanError("Generate a new study plan preview.")
            snapshot = _snapshot(connection, actor, now)
            if (
                original.snapshot != snapshot
                or original.daily_budget_minutes
                != _preferences(connection, actor).daily_budget_minutes
            ):
                raise StalePlanError("The study plan changed. Generate a new preview.")
            projected = preview_plan(
                snapshot,
                preview.plan_date,
                preview.budget_minutes,
                preview_ref=preview.preview_ref,
            )
            if projected != preview:
                raise StalePlanError("The study plan changed. Generate a new preview.")
            rows = StudySessionRepository(connection).create_many(
                (
                    (
                        row.topic_id,
                        SessionDraft(
                            scheduled_date=preview.plan_date, planned_minutes=row.allocated_minutes
                        ),
                    )
                    for row in preview.allocations
                ),
                as_of=now.date(),
            )
            receipt = json.dumps(
                [(row.session_id, row.topic_id, row.planned_minutes) for row in rows]
            )
            mutations.save_plan_receipt(
                actor,
                preview.preview_ref,
                preview.plan_date.isoformat(),
                _preview_digest(preview),
                receipt,
            )
            return PlanSaveResult(rows, sum(row.planned_minutes for row in rows))

        return self._access.run("session:write", save, write=True, action="plan.save")

    @staticmethod
    def _decode_receipt(receipt: str, plan_date: date) -> tuple[StudySessionView, ...]:
        """Read the stored plan-save receipt and recover its active session records."""
        return tuple(
            StudySessionView(
                session_id=session_id,
                topic_id=topic_id,
                scheduled_date=plan_date,
                planned_minutes=minutes,
            )
            for session_id, topic_id, minutes in json.loads(receipt)
        )

    def list_available_undo(self) -> list[UndoSummary]:
        """Return the current account's available actions under its live permissions."""
        return self._access.run("undo:read", lambda c, actor: AcademicMutations(c).list_undo(actor))

    def undo(self, undo_id: int) -> UndoReceipt:
        """Recheck access, reverse an available action, and return the restoration receipt."""

        def reverse(connection, actor):
            """Recheck the original operation's live permission and apply the recorded inverse."""
            mutations = AcademicMutations(connection)
            action = mutations.get_undo(actor, undo_id)
            self._access.require_additional(connection, action.permission)
            if action.entity == UndoEntity.COURSE:
                if action.after["owner_id"] != actor:
                    raise AuthorizationDenied("This record is unavailable.")
            else:
                parent = (
                    ("course", action.after["course_id"])
                    if action.entity == UndoEntity.TOPIC
                    else ("topic", action.after["topic_id"])
                )
                self._access.authorization.require_owner(connection, actor, *parent)
            mutations.reverse(action, datetime.now(UTC))
            return UndoReceipt(undo_id, {action.entity: (action.record_id,)})

        return self._access.run("undo:apply", reverse, write=True, action="undo.apply")

    def _delete(
        self, entity: UndoEntity, permission: str, record_id: int, label: str
    ) -> DeleteReceipt:
        """Archive the eligible record and record the information needed to restore it."""

        def archive(connection, actor):
            """Archive the allowed record and persist the undo details."""
            now = datetime.now(UTC)
            mutations = AcademicMutations(connection)
            before = mutations.snapshot(entity, record_id)
            mutations.archive(entity, record_id, now)
            undo_id = mutations.add_undo(
                actor,
                entity,
                record_id,
                "delete",
                str(before[label]),
                before,
                now,
            )
            return DeleteReceipt(record_id, undo_id)

        return self._access.run(
            permission, archive, write=True, scope=(entity, record_id), action=f"{entity}.delete"
        )

    def advising_summary(self, learner_id: int) -> DashboardSummary:
        """Return academic progress only for an explicitly assigned learner."""

        def load(connection, actor):
            """Read the assigned learner's academic summary after checking the adviser scope."""
            self._access.authorization.require_adviser(connection, actor, learner_id)
            return dashboard_summary(_snapshot(connection, learner_id, datetime.now().astimezone()))

        return self._access.run("advising:read", load)

    def list_assigned_learners(self) -> list[AssignedLearnerView]:
        """List active learner assignments visible to the current adviser."""
        return self._access.run(
            "advising:read",
            lambda connection, actor: [
                AssignedLearnerView(user_id, username)
                for user_id, username in AuthorizationRepository(connection).assigned_learners(
                    actor
                )
            ],
        )

    def submit_plan(self, preview_ref: str) -> int:
        """Submit an already saved plan belonging to the current account."""

        def submit(connection, actor):
            """Validate the saved allocations and record a stable review submission."""
            mutations = AcademicMutations(connection)
            if not isinstance(preview_ref, str) or not preview_ref:
                raise NotFoundError("This saved plan is unavailable.")
            saved = mutations.submittable_plan(actor, preview_ref)
            if saved is None:
                raise NotFoundError("This saved plan is unavailable.")
            existing = mutations.submitted_plan_id(preview_ref)
            if existing is not None:
                return existing
            day, receipt = saved
            allocations = []
            for session_id, topic_id, minutes in json.loads(receipt):
                self._access.authorization.require_owner(
                    connection, actor, "study_session", session_id
                )
                session = _present(StudySessionRepository(connection).get(session_id))
                if (
                    session.status is not SessionStatus.PLANNED
                    or session.scheduled_date.isoformat() != day
                    or session.topic_id != topic_id
                    or session.planned_minutes != minutes
                ):
                    raise ConflictError("This plan changed before submission. Save a fresh plan.")
                allocations.append((session_id, minutes))
            if not allocations:
                raise ConflictError(
                    "Save a plan with at least one allocation before submitting it."
                )
            return mutations.submit_plan(
                actor, preview_ref, day, datetime.now(UTC).isoformat(), allocations
            )

        return self._access.run("session:write", submit, write=True, action="plan.submit")

    def list_plan_submissions(self) -> list[PlanSubmissionView]:
        """List the current learner's own plan review history."""
        return self._access.run(
            "session:read",
            lambda connection, actor: AcademicMutations(connection).list_submissions(actor),
        )

    def advising_submissions(self, learner_id: int) -> list[PlanSubmissionView]:
        """List submission snapshots for one explicitly assigned learner."""

        def load(connection, actor):
            """Recheck the adviser assignment before reading submissions."""
            self._access.authorization.require_adviser(connection, actor, learner_id)
            return AcademicMutations(connection).list_submissions(learner_id)

        return self._access.run("advising:read", load)

    def review_plan(self, submission_id: int, decision: str) -> None:
        """Allow an assigned adviser to review another account's submitted plan once."""

        def review(connection, actor):
            """Check adviser scope and reviewer separation before recording the decision."""
            repository = AuthorizationRepository(connection)
            owner = repository.submission_owner(submission_id)
            self._access.authorization.require_adviser(connection, actor, owner)
            if decision not in ("accepted", "changes_requested"):
                raise ValidationError("Choose a valid review decision.")
            if not repository.review(submission_id, actor, decision, datetime.now(UTC).isoformat()):
                raise ConflictError("This plan has already been reviewed.")

        self._access.run(
            "study_plan:review",
            review,
            write=True,
            action="study_plan.review",
            audit_target=("plan_submission", submission_id),
        )
