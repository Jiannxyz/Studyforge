"""Presentation state for planner recommendations, previews, and saves."""

from datetime import date

from services.academic_contracts import (
    PlanPreview,
    PlanSaveResult,
    PreferencesView,
    RankedTopic,
    SessionStatus,
    StudySessionView,
)
from services.application_errors import ApplicationError, StalePlanError
from services.planner_port import PlannerService


class PlannerViewModel:
    """Run synchronous planner commands through an injected application service.

    Call commands sequentially. Ranking and session rows describe the last
    successful responses. Preview and save errors are independent of list errors.
    """

    def __init__(
        self, service: PlannerService, *, preferences: PreferencesView = PreferencesView()
    ) -> None:
        self._service = service
        self._preview: PlanPreview | None = None
        self.default_budget_minutes = preferences.daily_budget_minutes
        self.ranked_topics: tuple[RankedTopic, ...] = ()
        self.sessions: tuple[StudySessionView, ...] = ()
        self.sessions_on_date: date | None = None
        self.is_loading_rankings = False
        self.is_loading_sessions = False
        self.is_previewing = False
        self.is_saving = False
        self.ranking_error: str | None = None
        self.session_error: str | None = None
        self.preview_error: str | None = None
        self.save_error: str | None = None

    @property
    def preview(self) -> PlanPreview | None:
        """Return the service-issued preview currently available for confirmation."""
        return self._preview

    @property
    def can_save(self) -> bool:
        """Indicate whether the current preview has allocations ready to submit."""
        return self._preview is not None and bool(self._preview.allocations) and not self.is_saving

    def load_rankings(self, course_id: int | None = None) -> bool:
        """Load ranked topics, preserving the last results on a service error."""
        self.ranking_error = None
        self.is_loading_rankings = True
        try:
            self.ranked_topics = tuple(self._service.rank_topics(course_id))
        except ApplicationError as exc:
            self.ranking_error = str(exc)
            return False
        finally:
            self.is_loading_rankings = False
        return True

    def load_sessions(
        self,
        on_date: date | None = None,
        topic_id: int | None = None,
        status: SessionStatus | None = None,
    ) -> bool:
        """Load session history for the requested filters."""
        self.session_error = None
        self.is_loading_sessions = True
        try:
            self.sessions = tuple(
                self._service.list_sessions(on_date=on_date, topic_id=topic_id, status=status)
            )
            self.sessions_on_date = on_date
        except ApplicationError as exc:
            self.session_error = str(exc)
            return False
        finally:
            self.is_loading_sessions = False
        return True

    def invalidate_preview(self) -> None:
        """Clear the current preview when the user changes the date or budget."""
        self._preview = None

    def preview_plan(
        self, plan_date: date, budget_minutes: int | None = None
    ) -> PlanPreview | None:
        """Request a fresh preview for a date and an optional one-time budget override."""
        self.invalidate_preview()
        self.preview_error = None
        self.save_error = None
        budget = self.default_budget_minutes if budget_minutes is None else budget_minutes
        if type(plan_date) is not date:
            self.preview_error = "Choose a local calendar date for the study plan."
            return None
        if type(budget) is not int or not 0 <= budget <= 1440:
            self.preview_error = "Enter a whole-minute budget from 0 to 1440."
            return None

        self.is_previewing = True
        try:
            self._preview = self._service.preview_plan(plan_date, budget)
        except ApplicationError as exc:
            self.preview_error = str(exc)
        finally:
            self.is_previewing = False
        return self._preview

    def save_plan(self) -> PlanSaveResult | None:
        """Submit the current preview and reload sessions for its date after a save."""
        self.save_error = None
        preview = self._preview
        if preview is None or not preview.allocations:
            self.save_error = "Generate a preview with study time before saving."
            return None

        self.is_saving = True
        try:
            saved = self._service.save_plan(preview)
        except StalePlanError:
            self.invalidate_preview()
            self.save_error = "The plan preview is out of date. Generate a new preview."
            return None
        except ApplicationError as exc:
            self.save_error = str(exc)
            return None
        finally:
            self.is_saving = False

        self.invalidate_preview()
        self.load_sessions(on_date=preview.plan_date)
        return saved
