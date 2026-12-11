"""Store soft deletes, undo snapshots, and durable plan receipts."""

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from itertools import groupby

from services.academic_contracts import (
    PlanSubmissionView,
    SubmittedAllocation,
    UndoEntity,
    UndoSummary,
)
from services.application_errors import ConflictError, NotFoundError

_SNAPSHOTS = {
    UndoEntity.COURSE: "SELECT * FROM courses WHERE course_id = ?",
    UndoEntity.TOPIC: "SELECT * FROM topics WHERE topic_id = ?",
    UndoEntity.ASSESSMENT_RESULT: "SELECT * FROM assessment_results WHERE result_id = ?",
    UndoEntity.STUDY_SESSION: "SELECT * FROM study_sessions WHERE session_id = ?",
}
_ARCHIVE = {
    UndoEntity.COURSE: "UPDATE courses SET deleted_at = ?"
    " WHERE course_id = ? AND deleted_at IS NULL",
    UndoEntity.TOPIC: "UPDATE topics SET deleted_at = ? WHERE topic_id = ? AND deleted_at IS NULL",
    UndoEntity.ASSESSMENT_RESULT: "UPDATE assessment_results SET deleted_at = ?"
    " WHERE result_id = ? AND deleted_at IS NULL",
    UndoEntity.STUDY_SESSION: "UPDATE study_sessions SET deleted_at = ?"
    " WHERE session_id = ? AND deleted_at IS NULL",
}
_RESTORE = {
    UndoEntity.COURSE: "UPDATE courses SET deleted_at = NULL WHERE course_id = ?",
    UndoEntity.TOPIC: "UPDATE topics SET deleted_at = NULL WHERE topic_id = ?",
    UndoEntity.ASSESSMENT_RESULT: (
        "UPDATE assessment_results SET deleted_at = NULL WHERE result_id = ?"
    ),
    UndoEntity.STUDY_SESSION: "UPDATE study_sessions SET deleted_at = NULL WHERE session_id = ?",
}
_DEPENDENTS = {
    UndoEntity.COURSE: ("SELECT 1 FROM topics WHERE course_id = ? AND deleted_at IS NULL",),
    UndoEntity.TOPIC: (
        "SELECT 1 FROM assessment_results WHERE topic_id = ? AND deleted_at IS NULL",
        "SELECT 1 FROM study_sessions WHERE topic_id = ? AND deleted_at IS NULL",
    ),
    UndoEntity.STUDY_SESSION: (
        "SELECT 1 FROM study_sessions WHERE rescheduled_from_id = ? AND deleted_at IS NULL",
    ),
}
_SESSION_FIELDS = ("scheduled_date", "planned_minutes", "actual_minutes", "status", "outcome_at")


@dataclass(frozen=True)
class StoredUndo:
    """A persisted, unconsumed undo action for the current account."""

    undo_id: int
    entity: UndoEntity
    record_id: int
    action: str
    before: dict
    after: dict

    @property
    def permission(self) -> str:
        """Return the current permission required to reverse the original operation."""
        return {
            UndoEntity.COURSE: "course:write",
            UndoEntity.TOPIC: "topic:write",
            UndoEntity.ASSESSMENT_RESULT: "assessment:write",
            UndoEntity.STUDY_SESSION: "session:write",
        }[self.entity]


class AcademicMutations:
    """Record and reverse business mutations inside the caller's transaction."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Bind compound academic writes to the caller's transaction."""
        self._connection = connection

    def snapshot(self, entity: UndoEntity, record_id: int) -> dict:
        """Return the current persisted fields for stale-undo detection."""
        cursor = self._connection.cursor()
        try:
            cursor.row_factory = sqlite3.Row
            row = cursor.execute(_SNAPSHOTS[entity], (record_id,)).fetchone()
            if row is None:
                raise NotFoundError("The academic record is unavailable.")
            return dict(row)
        finally:
            cursor.close()

    def archive(self, entity: UndoEntity, record_id: int, at: datetime) -> None:
        """Soft-delete an active record with no active dependents."""
        if self._has_dependents(entity, record_id):
            raise ConflictError("Archive the dependent records before deleting this record.")
        if self._connection.execute(_ARCHIVE[entity], (at.isoformat(), record_id)).rowcount != 1:
            raise NotFoundError("The academic record is unavailable.")

    def add_undo(
        self,
        actor: int,
        entity: UndoEntity,
        record_id: int,
        action: str,
        label: str,
        before: dict,
        at: datetime,
    ) -> int:
        """Save an undo receipt alongside its mutation."""
        after = self.snapshot(entity, record_id)
        return self._connection.execute(
            """
            INSERT INTO academic_undo (
                actor_id, entity, record_id, action, label, before_json, after_json, performed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING undo_id
            """,
            (
                actor,
                entity,
                record_id,
                action,
                label,
                json.dumps(before),
                json.dumps(after),
                at.isoformat(),
            ),
        ).fetchone()[0]

    def list_undo(self, actor: int) -> list[UndoSummary]:
        """List available actions newest first."""
        labels = {
            "delete": "Restore deleted record",
            "restore_session": "Restore study session",
            "withdraw_replacement": "Withdraw replacement session",
        }
        return [
            UndoSummary(undo_id, labels[action], label, datetime.fromisoformat(at))
            for undo_id, action, label, at in self._connection.execute(
                """
                SELECT undo_id, action, label, performed_at FROM academic_undo
                WHERE actor_id = ? AND consumed_at IS NULL ORDER BY undo_id DESC
                """,
                (actor,),
            )
        ]

    def get_undo(self, actor: int, undo_id: int) -> StoredUndo:
        """Read an active undo record belonging to the actor."""
        if type(undo_id) is not int or not 1 <= undo_id < 2**63:
            raise NotFoundError("This undo action is no longer available.")
        row = self._connection.execute(
            """
            SELECT entity, record_id, action, before_json, after_json FROM academic_undo
            WHERE undo_id = ? AND actor_id = ? AND consumed_at IS NULL
            """,
            (undo_id, actor),
        ).fetchone()
        if row is None:
            raise NotFoundError("This undo action is no longer available.")
        return StoredUndo(
            undo_id, UndoEntity(row[0]), row[1], row[2], json.loads(row[3]), json.loads(row[4])
        )

    def reverse(self, undo: StoredUndo, at: datetime) -> None:
        """Reverse an authorized action if its record and dependencies still allow it."""
        current = self.snapshot(undo.entity, undo.record_id)
        if current != undo.after:
            raise ConflictError("The record changed after this undo action was created.")
        if (
            undo.action == "restore_session"
            and current["status"] == "missed"
            and self._has_dependents(undo.entity, undo.record_id)
        ):
            raise ConflictError("Withdraw the replacement before restoring the missed session.")
        try:
            if undo.action == "delete":
                self._connection.execute(_RESTORE[undo.entity], (undo.record_id,))
            elif undo.action == "withdraw_replacement":
                self.archive(undo.entity, undo.record_id, at)
            else:
                self._connection.execute(
                    """
                    UPDATE study_sessions SET scheduled_date = ?, planned_minutes = ?,
                        actual_minutes = ?, status = ?, outcome_at = ? WHERE session_id = ?
                    """,
                    (*(undo.before[field] for field in _SESSION_FIELDS), undo.record_id),
                )
        except sqlite3.IntegrityError as error:
            raise ConflictError("Current records conflict with this undo action.") from error
        self._connection.execute(
            "UPDATE academic_undo SET consumed_at = ? WHERE undo_id = ?",
            (at.isoformat(), undo.undo_id),
        )

    def _has_dependents(self, entity: UndoEntity, record_id: int) -> bool:
        """Check whether the record has dependencies that prevent the proposed mutation."""
        return any(
            self._connection.execute(statement, (record_id,)).fetchone() is not None
            for statement in _DEPENDENTS.get(entity, ())
        )

    def plan_receipt(self, actor: int, reference: str) -> tuple[str, str] | None:
        """Read the original save receipt for an account's preview reference."""
        return self._connection.execute(
            "SELECT preview_digest, receipt FROM saved_plans"
            " WHERE actor_id = ? AND preview_ref = ?",
            (actor, reference),
        ).fetchone()

    def save_plan_receipt(
        self, actor: int, reference: str, day: str, preview_digest: str, receipt: str
    ) -> None:
        """Write the original receipt in the same transaction as the planned sessions."""
        self._connection.execute(
            """
            INSERT INTO saved_plans (preview_ref, actor_id, plan_date, preview_digest, receipt)
            VALUES (?, ?, ?, ?, ?)
            """,
            (reference, actor, day, preview_digest, receipt),
        )

    def submittable_plan(self, actor: int, reference: str) -> tuple[str, str] | None:
        """Return the saved plan's date and archived allocations for its own account."""
        return self._connection.execute(
            "SELECT plan_date, receipt FROM saved_plans WHERE actor_id = ? AND preview_ref = ?",
            (actor, reference),
        ).fetchone()

    def submitted_plan_id(self, reference: str) -> int | None:
        """Find the original submission for a previously authorized saved plan."""
        row = self._connection.execute(
            "SELECT submission_id FROM submitted_saved_plans WHERE preview_ref = ?", (reference,)
        ).fetchone()
        return row[0] if row else None

    def submit_plan(
        self, actor: int, reference: str, day: str, at: str, sessions: list[tuple[int, int]]
    ) -> int:
        """Archive the submitted plan's allocation for later review."""
        submission = self._connection.execute(
            "INSERT INTO plan_submissions (author_id, plan_date, submitted_at) "
            "VALUES (?, ?, ?) RETURNING submission_id",
            (actor, day, at),
        ).fetchone()[0]
        self._connection.executemany(
            """
            INSERT INTO submitted_plan_sessions (submission_id, session_id, planned_minutes)
            VALUES (?, ?, ?)
            """,
            ((submission, session_id, minutes) for session_id, minutes in sessions),
        )
        self._connection.execute(
            "INSERT INTO submitted_saved_plans (preview_ref, submission_id) VALUES (?, ?)",
            (reference, submission),
        )
        return submission

    def list_submissions(self, owner: int) -> list[PlanSubmissionView]:
        """Build review records for one account already authorized by the service."""
        rows = self._connection.execute(
            """
            SELECT p.submission_id, p.plan_date, p.submitted_at, p.reviewer_id, p.reviewed_at,
                p.decision, s.session_id, s.planned_minutes
            FROM plan_submissions AS p
            JOIN submitted_plan_sessions AS s ON s.submission_id = p.submission_id
            WHERE p.author_id = ? ORDER BY p.submission_id DESC, s.session_id
            """,
            (owner,),
        )
        return [
            PlanSubmissionView(
                submission_id,
                owner,
                date.fromisoformat(plan_day),
                datetime.fromisoformat(submitted),
                tuple(
                    SubmittedAllocation(session_id, minutes) for *_, session_id, minutes in group
                ),
                reviewer,
                datetime.fromisoformat(reviewed) if reviewed else None,
                decision,
            )
            for (
                submission_id,
                plan_day,
                submitted,
                reviewer,
                reviewed,
                decision,
            ), group in groupby(rows, key=lambda row: row[:6])
        ]
