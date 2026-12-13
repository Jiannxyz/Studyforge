"""Flet-free state and commands for Topic Management."""

from collections.abc import Callable
from datetime import date

from services.academic_contracts import (
    DeleteReceipt,
    Saved,
    TopicDraft,
    TopicView,
    UndoEntity,
    UndoReceipt,
)
from services.application_errors import ApplicationError
from services.topic_port import TopicService
from viewmodels.app_state import AcademicChange, AcademicState


class TopicsViewModel:
    """Load and edit course topics through an injected application service."""

    def __init__(
        self, service: TopicService, *, academic_state: AcademicState | None = None
    ) -> None:
        self._service = service
        self._academic_state = academic_state
        self.course_id: int | None = None
        self.search = ""
        self.topics: tuple[TopicView, ...] = ()
        self.selected_topic: TopicView | None = None
        self.last_deleted: DeleteReceipt | None = None
        self.is_loading = False
        self.is_loading_detail = False
        self.is_saving = False
        self.list_error: str | None = None
        self.detail_error: str | None = None
        self.save_error: str | None = None
        self._unsubscribe_academic = (
            academic_state.subscribe(self._refresh_learning_evidence)
            if academic_state is not None
            else None
        )
        self._unsubscribe_undo = (
            academic_state.subscribe_undo_applied(self._refresh_after_undo)
            if academic_state is not None
            else None
        )

    def close(self) -> None:
        """Unsubscribe from shared refreshes when the topics workspace closes."""
        if self._unsubscribe_academic is not None:
            self._unsubscribe_academic()
        if self._unsubscribe_undo is not None:
            self._unsubscribe_undo()

    def _refresh_learning_evidence(self, change: AcademicChange) -> None:
        if change in (AcademicChange.ASSESSMENTS_CHANGED, AcademicChange.STUDY_SESSIONS_CHANGED):
            if self.course_id is not None:
                self.load_topics(self.course_id, self.search)
            if self.selected_topic is not None:
                self.load_topic(self.selected_topic.topic_id)

    def _refresh_after_undo(self, receipt: UndoReceipt) -> None:
        evidence_changed = receipt.affects(UndoEntity.ASSESSMENT_RESULT) or receipt.affects(
            UndoEntity.STUDY_SESSION
        )
        if self.course_id is not None and (
            evidence_changed
            or receipt.affects(UndoEntity.TOPIC)
            or receipt.affects(UndoEntity.COURSE, self.course_id)
        ):
            self.load_topics(self.course_id, self.search)
        selected = self.selected_topic
        if selected is not None and (
            evidence_changed
            or receipt.affects(UndoEntity.TOPIC, selected.topic_id)
            or receipt.affects(UndoEntity.COURSE, selected.course_id)
        ):
            self.load_topic(selected.topic_id)

    @property
    def is_empty(self) -> bool:
        """Indicate whether the last confirmed course list contains no matching topics."""
        return self.course_id is not None and not self.topics

    def load_topics(self, course_id: int, search: str = "") -> bool:
        """Load a course list while keeping the last confirmed result on failure."""
        self.list_error = None
        self.is_loading = True
        try:
            topics = tuple(self._service.list_topics(course_id, search))
        except ApplicationError as error:
            self.list_error = str(error)
            return False
        finally:
            self.is_loading = False

        self.topics = topics
        self.course_id = course_id
        self.search = search
        if self.selected_topic is not None and self.selected_topic.course_id != course_id:
            self.selected_topic = None
            self.detail_error = None
        return True

    def load_topic(self, topic_id: int) -> TopicView | None:
        """Load the selected topic's details and derived learning metrics."""
        self.detail_error = None
        self.is_loading_detail = True
        try:
            topic = self._service.get_topic(topic_id)
        except ApplicationError as error:
            self.detail_error = str(error)
            return None
        finally:
            self.is_loading_detail = False

        self.selected_topic = topic
        return topic

    def create_topic(
        self,
        course_id: int,
        title: str,
        difficulty: int = 3,
        next_assessment_on: date | None = None,
    ) -> Saved[TopicView] | None:
        """Validate the form and create a topic in the given course."""
        return self._save_topic(
            lambda draft: self._service.create_topic(course_id, draft),
            title,
            difficulty,
            next_assessment_on,
        )

    def update_topic(
        self, topic_id: int, title: str, difficulty: int, next_assessment_on: date | None
    ) -> Saved[TopicView] | None:
        """Validate and submit changes to an existing topic."""
        return self._save_topic(
            lambda draft: self._service.update_topic(topic_id, draft),
            title,
            difficulty,
            next_assessment_on,
        )

    def delete_topic(self, topic_id: int) -> DeleteReceipt | None:
        """Submit a confirmed delete and retain the undo reference even if refresh fails."""
        self.save_error = None
        self.is_saving = True
        try:
            deleted = self._service.delete_topic(topic_id)
        except ApplicationError as error:
            self.save_error = str(error)
            return None
        finally:
            self.is_saving = False

        self.last_deleted = deleted
        if self.selected_topic is not None and self.selected_topic.topic_id == deleted.record_id:
            self.selected_topic = None
            self.detail_error = None
        if self._academic_state is not None:
            self._academic_state.notify(AcademicChange.TOPICS_CHANGED, undo_id=deleted.undo_id)
        if self.course_id is not None:
            self.load_topics(self.course_id, self.search)
        return deleted

    def _save_topic(
        self,
        save: Callable[[TopicDraft], Saved[TopicView]],
        title: str,
        difficulty: int,
        next_assessment_on: date | None,
    ) -> Saved[TopicView] | None:
        self.save_error = None
        self.is_saving = True
        try:
            draft = TopicDraft(
                title=title, difficulty=difficulty, next_assessment_on=next_assessment_on
            )
            saved = save(draft)
        except ApplicationError as error:
            self.save_error = str(error)
            return None
        finally:
            self.is_saving = False

        topic = saved.record
        if self.selected_topic is not None and self.selected_topic.topic_id == topic.topic_id:
            self.selected_topic = topic
            self.detail_error = None
        if self._academic_state is not None:
            self._academic_state.notify(AcademicChange.TOPICS_CHANGED, undo_id=saved.undo_id)
        if self.course_id is None or self.course_id == topic.course_id:
            self.load_topics(topic.course_id, self.search)
        return saved
