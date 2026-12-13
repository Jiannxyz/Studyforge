"""Flet-free state and commands for Assessment Result Management."""

from collections.abc import Callable
from datetime import date

from services.academic_contracts import (
    AssessmentResultDraft,
    AssessmentResultView,
    DeleteReceipt,
    Saved,
    UndoEntity,
    UndoReceipt,
)
from services.application_errors import ApplicationError
from services.assessment_port import AssessmentService
from viewmodels.app_state import AcademicChange, AcademicState


class AssessmentsViewModel:
    """Load and edit assessment history through the application service."""

    def __init__(
        self, service: AssessmentService, *, academic_state: AcademicState | None = None
    ) -> None:
        self._service = service
        self._academic_state = academic_state
        self.topic_id: int | None = None
        self.search = ""
        self.results: tuple[AssessmentResultView, ...] = ()
        self.selected_result: AssessmentResultView | None = None
        self.last_saved: Saved[AssessmentResultView] | None = None
        self.last_deleted: DeleteReceipt | None = None
        self.is_loading = False
        self.is_loading_detail = False
        self.is_saving = False
        self.list_error: str | None = None
        self.detail_error: str | None = None
        self.save_error: str | None = None
        self._unsubscribe_undo = (
            academic_state.subscribe_undo_applied(self._refresh_after_undo)
            if academic_state is not None
            else None
        )

    def close(self) -> None:
        """Unsubscribe from undo refreshes when the assessments view closes."""
        if self._unsubscribe_undo is not None:
            self._unsubscribe_undo()

    def _refresh_after_undo(self, receipt: UndoReceipt) -> None:
        courses_changed = receipt.affects(UndoEntity.COURSE)
        if self.topic_id is not None and (
            courses_changed
            or receipt.affects(UndoEntity.TOPIC, self.topic_id)
            or receipt.affects(UndoEntity.ASSESSMENT_RESULT)
        ):
            self.load_results(self.topic_id, self.search)
        selected = self.selected_result
        if selected is not None and (
            courses_changed
            or receipt.affects(UndoEntity.TOPIC, selected.topic_id)
            or receipt.affects(UndoEntity.ASSESSMENT_RESULT, selected.result_id)
        ):
            self.load_result(selected.result_id)

    @property
    def is_empty(self) -> bool:
        """Indicate whether the last confirmed topic list has no matching attempts."""
        return self.topic_id is not None and not self.results

    def load_results(self, topic_id: int, search: str = "") -> bool:
        """Load assessment history for a topic, optionally filtered by name."""
        self.list_error = None
        self.is_loading = True
        try:
            results = tuple(self._service.list_assessment_results(topic_id, search))
        except ApplicationError as error:
            self.list_error = str(error)
            return False
        finally:
            self.is_loading = False

        self.results = results
        self.topic_id = topic_id
        self.search = search
        if self.selected_result is not None and self.selected_result.topic_id != topic_id:
            self.selected_result = None
            self.detail_error = None
        return True

    def load_result(self, result_id: int) -> AssessmentResultView | None:
        """Load an attempt's details while preserving the last detail on failure."""
        self.detail_error = None
        self.is_loading_detail = True
        try:
            result = self._service.get_assessment_result(result_id)
        except ApplicationError as error:
            self.detail_error = str(error)
            return None
        finally:
            self.is_loading_detail = False

        self.selected_result = result
        return result

    def record_assessment_result(
        self,
        topic_id: int,
        assessment_name: str,
        attempted_on: date,
        score_percent: float,
        attempt_no: int = 1,
    ) -> Saved[AssessmentResultView] | None:
        """Validate the form and submit a new attempt, including a numbered retake."""
        return self._save_result(
            lambda draft: self._service.record_assessment_result(topic_id, draft),
            assessment_name,
            attempted_on,
            score_percent,
            attempt_no,
        )

    def update_assessment_result(
        self,
        result_id: int,
        assessment_name: str,
        attempted_on: date,
        score_percent: float,
        attempt_no: int,
    ) -> Saved[AssessmentResultView] | None:
        """Validate and submit corrections for a previously recorded result."""
        return self._save_result(
            lambda draft: self._service.update_assessment_result(result_id, draft),
            assessment_name,
            attempted_on,
            score_percent,
            attempt_no,
        )

    def record_retake(
        self, result_id: int, attempted_on: date, score_percent: float
    ) -> Saved[AssessmentResultView] | None:
        """Submit a retake keyed by the selected result and refresh shared state."""
        return self._save(
            lambda: self._service.record_retake(result_id, attempted_on, score_percent)
        )

    def delete_assessment_result(self, result_id: int) -> DeleteReceipt | None:
        """Submit a confirmed delete and return the service's undo reference."""
        self.save_error = None
        self.is_saving = True
        try:
            deleted = self._service.delete_assessment_result(result_id)
        except ApplicationError as error:
            self.save_error = str(error)
            return None
        finally:
            self.is_saving = False

        self.last_deleted = deleted
        if self.selected_result is not None and self.selected_result.result_id == deleted.record_id:
            self.selected_result = None
            self.detail_error = None
        if self._academic_state is not None:
            self._academic_state.notify(AcademicChange.ASSESSMENTS_CHANGED, undo_id=deleted.undo_id)
        if self.topic_id is not None:
            self.load_results(self.topic_id, self.search)
        return deleted

    def _save_result(
        self,
        save: Callable[[AssessmentResultDraft], Saved[AssessmentResultView]],
        assessment_name: str,
        attempted_on: date,
        score_percent: float,
        attempt_no: int,
    ) -> Saved[AssessmentResultView] | None:
        def save_draft() -> Saved[AssessmentResultView]:
            draft = AssessmentResultDraft(
                assessment_name=assessment_name,
                attempted_on=attempted_on,
                score_percent=score_percent,
                attempt_no=attempt_no,
            )
            return save(draft)

        return self._save(save_draft)

    def _save(
        self, command: Callable[[], Saved[AssessmentResultView]]
    ) -> Saved[AssessmentResultView] | None:
        self.save_error = None
        self.is_saving = True
        try:
            saved = command()
        except ApplicationError as error:
            self.save_error = str(error)
            return None
        finally:
            self.is_saving = False

        self.last_saved = saved
        result = saved.record
        if self.selected_result is not None and self.selected_result.result_id == result.result_id:
            self.selected_result = result
            self.detail_error = None
        if self._academic_state is not None:
            self._academic_state.notify(AcademicChange.ASSESSMENTS_CHANGED, undo_id=saved.undo_id)
        if self.topic_id is None or self.topic_id == result.topic_id:
            self.load_results(result.topic_id, self.search)
        return saved
