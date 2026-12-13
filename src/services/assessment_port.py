"""Assessment operations consumed by the Assessments ViewModel."""

from datetime import date
from typing import Protocol

from services.academic_contracts import (
    AssessmentResultDraft,
    AssessmentResultView,
    DeleteReceipt,
    Saved,
)


class AssessmentService(Protocol):
    """Application interface for assessment attempts and score corrections."""

    def list_assessment_results(
        self, topic_id: int, search: str = ""
    ) -> list[AssessmentResultView]:
        """Return matching active attempts ordered by date and result ID."""
        ...

    def get_assessment_result(self, result_id: int) -> AssessmentResultView:
        """Return the requested active assessment attempt."""
        ...

    def record_assessment_result(
        self, topic_id: int, draft: AssessmentResultDraft
    ) -> Saved[AssessmentResultView]:
        """Record a first attempt or retake using the draft's attempt number."""
        ...

    def update_assessment_result(
        self, result_id: int, draft: AssessmentResultDraft
    ) -> Saved[AssessmentResultView]:
        """Correct the existing attempt and return the persisted result."""
        ...

    def record_retake(
        self, result_id: int, attempted_on: date, score_percent: float
    ) -> Saved[AssessmentResultView]:
        """Record the next attempt for the selected assessment."""
        ...

    def delete_assessment_result(self, result_id: int) -> DeleteReceipt:
        """Remove the attempt and return its reference for the shared undo service."""
        ...
