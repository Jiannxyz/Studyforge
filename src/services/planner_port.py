"""Planner operations consumed by the Planner ViewModel."""

from datetime import date
from typing import Protocol

from services.academic_contracts import (
    DeleteReceipt,
    PlanPreview,
    PlanSaveResult,
    PlanSubmissionView,
    RankedTopic,
    Saved,
    SessionDraft,
    SessionStatus,
    StudySessionView,
)


class PlannerService(Protocol):
    """Interface for approved academic planning and study-session history."""

    def rank_topics(self, course_id: int | None = None) -> list[RankedTopic]:
        """Return ordered recommendations for the requested course or current scope."""
        ...

    def list_sessions(
        self,
        on_date: date | None = None,
        topic_id: int | None = None,
        status: SessionStatus | None = None,
    ) -> list[StudySessionView]:
        """Return study sessions matching the supplied filters."""
        ...

    def get_session(self, session_id: int) -> StudySessionView:
        """Return the active session with the requested identifier."""
        ...

    def create_session(self, topic_id: int, draft: SessionDraft) -> Saved[StudySessionView]:
        """Manually schedule a session and return the persisted record."""
        ...

    def reschedule_session(self, session_id: int, draft: SessionDraft) -> Saved[StudySessionView]:
        """Move a planned session or replace a missed one, with an undo reference."""
        ...

    def change_session_status(
        self, session_id: int, status: SessionStatus, actual_minutes: int | None = None
    ) -> Saved[StudySessionView]:
        """Start, complete, or mark a session missed, with an undo reference."""
        ...

    def delete_session(self, session_id: int) -> DeleteReceipt:
        """Remove the session and return its reference for the shared undo service."""
        ...

    def preview_plan(self, plan_date: date, budget_minutes: int) -> PlanPreview:
        """Calculate a read-only plan preview for the given date and budget."""
        ...

    def save_plan(self, preview: PlanPreview) -> PlanSaveResult:
        """Save a still-valid preview and return the persisted sessions."""
        ...

    def submit_plan(self, preview_ref: str) -> int:
        """Submit a plan that the current account previously saved."""
        ...

    def list_plan_submissions(self) -> list[PlanSubmissionView]:
        """List the current account's own submissions and their decisions."""
        ...

    def advising_submissions(self, learner_id: int) -> list[PlanSubmissionView]:
        """List submissions for one active learner assigned to the current adviser."""
        ...

    def review_plan(self, submission_id: int, decision: str) -> None:
        """Record an assigned adviser's decision on another account's submission."""
        ...
