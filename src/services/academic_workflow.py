"""Date-dependent rules for ordinary academic actions."""

from datetime import date

from services.academic_contracts import (
    AssessmentResultDraft,
    SessionDraft,
    SessionStatus,
    StudySessionView,
    validate_actual_minutes,
)
from services.application_errors import InvalidTransitionError, ValidationError

_NEXT_STATUSES = {
    SessionStatus.PLANNED: (SessionStatus.IN_PROGRESS, SessionStatus.MISSED),
    SessionStatus.IN_PROGRESS: (SessionStatus.COMPLETED, SessionStatus.MISSED),
}


def _require_local_date(as_of: date) -> None:
    if type(as_of) is not date:
        raise ValidationError("Use a local calendar date to check this action.")


def validate_assessment_date(draft: AssessmentResultDraft, *, as_of: date) -> None:
    """Accept an assessment attempt recorded for today or an earlier date."""
    _require_local_date(as_of)
    if draft.attempted_on > as_of:
        raise ValidationError("The assessment attempt date cannot be in the future.")


def validate_session_schedule(draft: SessionDraft, *, as_of: date) -> None:
    """Require today or a future local date when scheduling a session."""
    _require_local_date(as_of)
    if draft.scheduled_date < as_of:
        raise ValidationError("Choose today or a future date for the study session.")


def _is_transition_too_early(session: StudySessionView, status: SessionStatus, as_of: date) -> bool:
    return status in (SessionStatus.IN_PROGRESS, SessionStatus.MISSED) and (
        session.scheduled_date > as_of
    )


def available_session_transitions(
    session: StudySessionView, *, as_of: date
) -> tuple[SessionStatus, ...]:
    """Return the status actions allowed for the record and local date."""
    _require_local_date(as_of)
    return tuple(
        status
        for status in _NEXT_STATUSES.get(session.status, ())
        if not _is_transition_too_early(session, status, as_of)
    )


def validate_session_transition(
    session: StudySessionView,
    new_status: SessionStatus,
    *,
    as_of: date,
    actual_minutes: int | None = None,
) -> None:
    """Validate a status change and any actual minutes for a study session."""
    _require_local_date(as_of)
    if not isinstance(new_status, SessionStatus):
        raise ValidationError("Choose a valid study-session status.")
    if new_status not in _NEXT_STATUSES.get(session.status, ()):
        current = session.status.value.replace("_", " ")
        target = new_status.value.replace("_", " ")
        raise InvalidTransitionError(f"Cannot change a session from {current} to {target}.")
    if _is_transition_too_early(session, new_status, as_of):
        raise InvalidTransitionError(
            "You can start the session or mark it missed on or after its scheduled date."
        )
    validate_actual_minutes(actual_minutes, required=new_status == SessionStatus.COMPLETED)


def validate_session_reschedule(
    session: StudySessionView,
    draft: SessionDraft,
    *,
    as_of: date,
) -> None:
    """Check the date and eligibility for a planned move or missed-session replacement."""
    if session.status not in (SessionStatus.PLANNED, SessionStatus.MISSED):
        raise InvalidTransitionError("Only planned or missed study sessions can be rescheduled.")
    validate_session_schedule(draft, as_of=as_of)
