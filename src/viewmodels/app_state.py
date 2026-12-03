"""Shared notifications for confirmed academic changes."""

import logging
from collections.abc import Callable
from enum import StrEnum
from threading import Lock

logger = logging.getLogger(__name__)


class AcademicChange(StrEnum):
    """Successful mutations that can invalidate other academic views."""

    COURSE_CREATED = "course_created"
    TOPICS_CHANGED = "topics_changed"
    ASSESSMENTS_CHANGED = "assessments_changed"
    STUDY_SESSIONS_CHANGED = "study_sessions_changed"
    PLAN_SAVED = "plan_saved"


class AcademicState:
    """Notify views of confirmed changes without caching protected records."""

    def __init__(self) -> None:
        self._subscribers: dict[object, Callable[[AcademicChange], None]] = {}
        self._lock = Lock()

    def subscribe(self, callback: Callable[[AcademicChange], None]) -> Callable[[], None]:
        """Register a listener and return its idempotent unsubscribe function."""
        key = object()
        with self._lock:
            self._subscribers[key] = callback

        def unsubscribe() -> None:
            with self._lock:
                self._subscribers.pop(key, None)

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
