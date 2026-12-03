"""Shared application operations for undoing confirmed academic mutations."""

from typing import Protocol

from services.academic_contracts import UndoReceipt, UndoSummary


class UndoService(Protocol):
    """Undo operations for the current account resolved by the application service."""

    def list_available_undo(self) -> list[UndoSummary]:
        """Return available persisted actions, newest first, including after restart."""
        ...

    def undo(self, undo_id: int) -> UndoReceipt:
        """Restore and consume the action atomically, returning affected academic IDs.

        Unavailable or consumed actions raise NotFoundError. Actions blocked by
        later changes raise ConflictError. Receipt groups use UndoEntity keys.
        """
        ...
