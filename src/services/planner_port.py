"""Planner operations consumed by the Planner ViewModel."""

from datetime import date
from typing import Protocol

from services.academic_contracts import (
    PlanPreview,
    PlanSaveResult,
    RankedTopic,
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

    def preview_plan(self, plan_date: date, budget_minutes: int) -> PlanPreview:
        """Calculate a read-only plan preview for the given date and budget."""
        ...

    def save_plan(self, preview: PlanPreview) -> PlanSaveResult:
        """Save a still-valid preview and return the persisted sessions."""
        ...
