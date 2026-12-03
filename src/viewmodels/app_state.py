"""Shared notifications for confirmed academic changes and study preferences."""

import logging
from collections.abc import Callable
from enum import StrEnum
from threading import Lock

from services.academic_contracts import PreferencesView, UndoReceipt

logger = logging.getLogger(__name__)


class AcademicChange(StrEnum):
    """Successful mutations that can invalidate other academic views."""

    COURSE_CREATED = "course_created"
    COURSES_CHANGED = "courses_changed"
    TOPICS_CHANGED = "topics_changed"
    ASSESSMENTS_CHANGED = "assessments_changed"
    STUDY_SESSIONS_CHANGED = "study_sessions_changed"
    PLAN_SAVED = "plan_saved"
    UNDO_APPLIED = "undo_applied"


class AcademicState:
    """Share confirmed changes and settings within one account's application state."""

    def __init__(self) -> None:
        self._subscribers: dict[object, Callable[[AcademicChange], None]] = {}
        self._preference_subscribers: dict[object, Callable[[PreferencesView], None]] = {}
        self._undo_available_subscribers: dict[object, Callable[[int], None]] = {}
        self._undo_applied_subscribers: dict[object, Callable[[UndoReceipt], None]] = {}
        self._preferences: PreferencesView | None = None
        self._lock = Lock()

    def subscribe(self, callback: Callable[[AcademicChange], None]) -> Callable[[], None]:
        """Register a listener and return its idempotent unsubscribe function."""
        return self._subscribe(self._subscribers, callback)

    @property
    def preferences(self) -> PreferencesView | None:
        """Return the most recent confirmed settings, if loaded or saved."""
        with self._lock:
            return self._preferences

    def subscribe_preferences(
        self, callback: Callable[[PreferencesView], None]
    ) -> Callable[[], None]:
        """Listen for confirmed settings changes and return an unsubscribe function."""
        return self._subscribe(self._preference_subscribers, callback)

    def update_preferences(self, preferences: PreferencesView) -> None:
        """Publish a changed settings snapshot after a successful service response."""
        with self._lock:
            if preferences == self._preferences:
                return
            self._preferences = preferences
            callbacks = tuple(self._preference_subscribers.values())
        self._dispatch(callbacks, preferences, "preferences update")

    def subscribe_undo_available(self, callback: Callable[[int], None]) -> Callable[[], None]:
        """Listen for references returned by confirmed reversible mutations."""
        return self._subscribe(self._undo_available_subscribers, callback)

    def subscribe_undo_applied(self, callback: Callable[[UndoReceipt], None]) -> Callable[[], None]:
        """Listen for affected records after a confirmed undo."""
        return self._subscribe(self._undo_applied_subscribers, callback)

    def _subscribe[T](
        self, subscribers: dict[object, Callable[[T], None]], callback: Callable[[T], None]
    ) -> Callable[[], None]:
        key = object()
        with self._lock:
            subscribers[key] = callback

        def unsubscribe() -> None:
            with self._lock:
                subscribers.pop(key, None)

        return unsubscribe

    def notify(self, change: AcademicChange, *, undo_id: int | None = None) -> None:
        """Deliver a confirmed change and any undo reference returned with it."""
        self._deliver(self._subscribers, change, change.value)
        if undo_id is not None:
            self._deliver(self._undo_available_subscribers, undo_id, "available undo")

    def notify_undo_applied(self, receipt: UndoReceipt) -> None:
        """Invalidate derived state and let loaded academic views refresh affected records."""
        self.notify(AcademicChange.UNDO_APPLIED)
        self._deliver(self._undo_applied_subscribers, receipt, "undo receipt")

    def _deliver[T](
        self, subscribers: dict[object, Callable[[T], None]], item: T, label: str
    ) -> None:
        with self._lock:
            callbacks = tuple(subscribers.values())
        self._dispatch(callbacks, item, label)

    def _dispatch[T](self, callbacks: tuple[Callable[[T], None], ...], item: T, label: str) -> None:
        for callback in callbacks:
            try:
                callback(item)
            except Exception:
                # An observer failure must not turn a confirmed save into a failed save.
                logger.warning("An academic subscriber could not handle %s.", label)
