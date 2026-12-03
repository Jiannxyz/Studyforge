"""Shared notifications for confirmed academic changes and study preferences."""

import logging
from collections.abc import Callable
from enum import StrEnum
from threading import Lock

from services.academic_contracts import PreferencesView

logger = logging.getLogger(__name__)


class AcademicChange(StrEnum):
    """Successful mutations that can invalidate other academic views."""

    COURSE_CREATED = "course_created"
    TOPICS_CHANGED = "topics_changed"
    ASSESSMENTS_CHANGED = "assessments_changed"
    STUDY_SESSIONS_CHANGED = "study_sessions_changed"
    PLAN_SAVED = "plan_saved"


class AcademicState:
    """Share confirmed changes and settings within one account's application state."""

    def __init__(self) -> None:
        self._subscribers: dict[object, Callable[[AcademicChange], None]] = {}
        self._preference_subscribers: dict[object, Callable[[PreferencesView], None]] = {}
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
            subscribers = tuple(self._preference_subscribers.values())
        for callback in subscribers:
            try:
                callback(preferences)
            except Exception:
                logger.warning("A preferences subscriber could not handle the update.")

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

    def notify(self, change: AcademicChange) -> None:
        """Deliver a confirmed change to the current subscribers."""
        with self._lock:
            subscribers = tuple(self._subscribers.values())

        for callback in subscribers:
            try:
                callback(change)
            except Exception:
                # An observer failure must not turn a confirmed save into a failed save.
                logger.warning("An academic subscriber could not handle %s.", change.value)
