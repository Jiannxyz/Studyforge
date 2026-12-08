"""Presentation state for planner recommendations, previews, and saves."""

from collections.abc import Callable
from datetime import date
from threading import Lock

from services.academic_contracts import (
    DeleteReceipt,
    PlanPreview,
    PlanSaveResult,
    PreferencesView,
    RankedTopic,
    Saved,
    SessionDraft,
    SessionStatus,
    StudySessionView,
    UndoEntity,
    UndoReceipt,
    validate_actual_minutes,
)
from services.academic_workflow import available_session_transitions, validate_session_transition
from services.application_errors import (
    ApplicationError,
    NotFoundError,
    StalePlanError,
    ValidationError,
)
from services.planner_port import PlannerService
from viewmodels.app_state import AcademicChange, AcademicState


class PlannerViewModel:
    """Run synchronous planner commands through an injected application service.

    Call commands sequentially. Ranking and session rows describe the last
    successful responses. Preview and save errors are independent of list errors.
    """

    def __init__(
        self,
        service: PlannerService,
        *,
        preferences: PreferencesView = PreferencesView(),
        academic_state: AcademicState | None = None,
    ) -> None:
        self._service = service
        self._academic_state = academic_state
        self._preview: PlanPreview | None = None
        self._preview_revision = 0
        self._preview_lock = Lock()
        self._preview_uses_default_budget = False
        self._rankings_course_id: int | None = None
        self._has_loaded_rankings = False
        self.default_budget_minutes = preferences.daily_budget_minutes
        self.ranked_topics: tuple[RankedTopic, ...] = ()
        self.sessions: tuple[StudySessionView, ...] = ()
        self.sessions_on_date: date | None = None
        self.sessions_topic_id: int | None = None
        self.sessions_status: SessionStatus | None = None
        self.has_loaded_sessions = False
        self.selected_session: StudySessionView | None = None
        self.last_session_save: Saved[StudySessionView] | None = None
        self.last_session_delete: DeleteReceipt | None = None
        self.last_plan_save: PlanSaveResult | None = None
        self.last_saved_preview_ref: str | None = None
        self.is_loading_rankings = False
        self.is_loading_sessions = False
        self.is_loading_session_detail = False
        self.is_saving_session = False
        self.is_previewing = False
        self.is_saving = False
        self.ranking_error: str | None = None
        self.session_error: str | None = None
        self.session_detail_error: str | None = None
        self.session_save_error: str | None = None
        self.preview_error: str | None = None
        self.save_error: str | None = None
        self._unsubscribe = (
            academic_state.subscribe(self._on_academic_change)
            if academic_state is not None
            else None
        )
        self._unsubscribe_preferences: Callable[[], None] | None = None
        self._unsubscribe_undo: Callable[[], None] | None = None
        if academic_state is not None:
            self._unsubscribe_undo = academic_state.subscribe_undo_applied(self._refresh_after_undo)
            self._unsubscribe_preferences = academic_state.subscribe_preferences(
                self._apply_preferences
            )
            current = academic_state.preferences
            if current is not None:
                self._apply_preferences(current)

    def close(self) -> None:
        """Unsubscribe when the planner view is no longer in use."""
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        if self._unsubscribe_preferences is not None:
            self._unsubscribe_preferences()
            self._unsubscribe_preferences = None
        if self._unsubscribe_undo is not None:
            self._unsubscribe_undo()
            self._unsubscribe_undo = None

    def _on_academic_change(self, change: AcademicChange) -> None:
        self.invalidate_preview()
        if self._has_loaded_rankings and change in (
            AcademicChange.COURSE_CREATED,
            AcademicChange.COURSES_CHANGED,
            AcademicChange.TOPICS_CHANGED,
            AcademicChange.ASSESSMENTS_CHANGED,
        ):
            self.load_rankings(self._rankings_course_id)

    def _refresh_after_undo(self, receipt: UndoReceipt) -> None:
        sessions_changed = receipt.affects(UndoEntity.STUDY_SESSION)
        topology_changed = receipt.affects(UndoEntity.COURSE) or receipt.affects(UndoEntity.TOPIC)
        if self.has_loaded_sessions and (sessions_changed or topology_changed):
            self.refresh_sessions()
        selected = self.selected_session
        if selected is not None and (
            receipt.affects(UndoEntity.STUDY_SESSION, selected.session_id)
            or receipt.affects(UndoEntity.TOPIC, selected.topic_id)
            or receipt.affects(UndoEntity.COURSE)
        ):
            self.load_session(selected.session_id, clear_missing=True)
        if self._has_loaded_rankings:
            self.load_rankings(self._rankings_course_id)

    def _apply_preferences(self, preferences: PreferencesView) -> None:
        with self._preview_lock:
            if preferences.daily_budget_minutes != self.default_budget_minutes:
                self.default_budget_minutes = preferences.daily_budget_minutes
                if self._preview_uses_default_budget:
                    self._clear_preview_locked()

    @property
    def preview(self) -> PlanPreview | None:
        """Return the service-issued preview currently available for confirmation."""
        return self._preview

    @property
    def can_save(self) -> bool:
        """Indicate whether the current preview has allocations ready to submit."""
        preview = self._preview
        return preview is not None and bool(preview.allocations) and not self.is_saving

    def load_rankings(self, course_id: int | None = None) -> bool:
        """Load ranked topics, preserving the last results on a service error."""
        self.ranking_error = None
        self.is_loading_rankings = True
        try:
            self.ranked_topics = tuple(self._service.rank_topics(course_id))
            self._rankings_course_id = course_id
            self._has_loaded_rankings = True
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
            self.sessions_topic_id = topic_id
            self.sessions_status = status
            self.has_loaded_sessions = True
        except ApplicationError as exc:
            self.session_error = str(exc)
            return False
        finally:
            self.is_loading_sessions = False
        return True

    @property
    def sessions_are_empty(self) -> bool:
        """Indicate whether the last confirmed session query returned no rows."""
        return self.has_loaded_sessions and not self.sessions

    def refresh_sessions(self) -> bool:
        """Reload session history using the last confirmed filters."""
        return self.load_sessions(
            self.sessions_on_date, self.sessions_topic_id, self.sessions_status
        )

    def load_session(
        self, session_id: int, *, clear_missing: bool = False
    ) -> StudySessionView | None:
        """Load session details, optionally clearing the selection if undo withdrew it."""
        self.session_detail_error = None
        self.is_loading_session_detail = True
        try:
            session = self._service.get_session(session_id)
        except ApplicationError as exc:
            self.session_detail_error = str(exc)
            if clear_missing and isinstance(exc, NotFoundError):
                self.selected_session = None
            return None
        finally:
            self.is_loading_session_detail = False
        self.selected_session = session
        return session

    def available_transitions(
        self, session: StudySessionView, *, as_of: date
    ) -> tuple[SessionStatus, ...]:
        """Return the status actions the view can offer for a session and local date."""
        return available_session_transitions(session, as_of=as_of)

    def create_session(
        self, topic_id: int, scheduled_date: date, planned_minutes: int
    ) -> Saved[StudySessionView] | None:
        """Validate the form and submit a new planned session."""
        return self._save_session(
            lambda: self._service.create_session(
                topic_id,
                SessionDraft(scheduled_date=scheduled_date, planned_minutes=planned_minutes),
            )
        )

    def reschedule_session(
        self, session_id: int, scheduled_date: date, planned_minutes: int
    ) -> Saved[StudySessionView] | None:
        """Submit a new date and duration for an eligible session."""
        return self._save_session(
            lambda: self._service.reschedule_session(
                session_id,
                SessionDraft(scheduled_date=scheduled_date, planned_minutes=planned_minutes),
            )
        )

    def change_session_status(
        self, session_id: int, status: SessionStatus, actual_minutes: int | None = None
    ) -> Saved[StudySessionView] | None:
        """Ask the service to start, complete, or mark a session missed."""

        def change() -> Saved[StudySessionView]:
            if not isinstance(status, SessionStatus):
                raise ValidationError("Choose a valid study-session status.")
            validate_actual_minutes(actual_minutes, required=status == SessionStatus.COMPLETED)
            selected = self.selected_session
            if selected is not None and selected.session_id == session_id:
                validate_session_transition(
                    selected,
                    status,
                    as_of=date.today(),
                    actual_minutes=actual_minutes,
                )
            return self._service.change_session_status(session_id, status, actual_minutes)

        return self._save_session(change)

    def delete_session(self, session_id: int) -> DeleteReceipt | None:
        """Submit a confirmed delete and retain the service's undo reference."""
        self.session_save_error = None
        self.is_saving_session = True
        try:
            deleted = self._service.delete_session(session_id)
        except ApplicationError as exc:
            self.session_save_error = str(exc)
            return None
        finally:
            self.is_saving_session = False

        self.last_session_delete = deleted
        if (
            self.selected_session is not None
            and self.selected_session.session_id == deleted.record_id
        ):
            self.selected_session = None
            self.session_detail_error = None
        self._notify_session_change(AcademicChange.STUDY_SESSIONS_CHANGED, undo_id=deleted.undo_id)
        self.refresh_sessions()
        if self._has_loaded_rankings:
            self.load_rankings(self._rankings_course_id)
        return deleted

    def _save_session(
        self, save: Callable[[], Saved[StudySessionView]]
    ) -> Saved[StudySessionView] | None:
        self.session_save_error = None
        self.is_saving_session = True
        try:
            saved = save()
        except ApplicationError as exc:
            self.session_save_error = str(exc)
            return None
        finally:
            self.is_saving_session = False

        self.last_session_save = saved
        if (
            self.selected_session is not None
            and self.selected_session.session_id == saved.record.session_id
        ):
            self.selected_session = saved.record
            self.session_detail_error = None
        self._notify_session_change(AcademicChange.STUDY_SESSIONS_CHANGED, undo_id=saved.undo_id)
        self.refresh_sessions()
        if saved.record.outcome_at is not None and self._has_loaded_rankings:
            self.load_rankings(self._rankings_course_id)
        return saved

    def _notify_session_change(self, change: AcademicChange, *, undo_id: int | None = None) -> None:
        self.invalidate_preview()
        if self._academic_state is not None:
            self._academic_state.notify(change, undo_id=undo_id)

    def invalidate_preview(self) -> None:
        """Clear the current preview when the user changes the date or budget."""
        with self._preview_lock:
            self._clear_preview_locked()

    def _clear_preview_locked(self) -> int:
        self._preview = None
        self._preview_uses_default_budget = False
        self._preview_revision += 1
        return self._preview_revision

    def preview_plan(
        self, plan_date: date, budget_minutes: int | None = None
    ) -> PlanPreview | None:
        """Request a fresh preview for a date and an optional one-time budget override."""
        with self._preview_lock:
            revision = self._clear_preview_locked()
            self._preview_uses_default_budget = budget_minutes is None
            budget = self.default_budget_minutes if budget_minutes is None else budget_minutes
        self.preview_error = None
        self.save_error = None
        if type(plan_date) is not date:
            self.preview_error = "Choose a local calendar date for the study plan."
            return None
        if type(budget) is not int or not 0 <= budget <= 1440:
            self.preview_error = "Enter a whole-minute budget from 0 to 1440."
            return None

        self.is_previewing = True
        try:
            preview = self._service.preview_plan(plan_date, budget)
        except ApplicationError as exc:
            self.preview_error = str(exc)
            return None
        finally:
            self.is_previewing = False

        with self._preview_lock:
            if revision != self._preview_revision:
                self.preview_error = "Planning data changed. Generate a new preview."
                return None
            self._preview = preview
            return preview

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

        self.last_plan_save = saved
        self.last_saved_preview_ref = preview.preview_ref
        self._notify_session_change(AcademicChange.PLAN_SAVED)
        self.load_sessions(on_date=preview.plan_date)
        return saved
