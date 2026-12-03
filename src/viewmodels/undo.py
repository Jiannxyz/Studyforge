"""Shared Flet-free commands for presenting and executing persisted undo actions."""

from threading import Lock

from services.academic_contracts import UndoReceipt, UndoSummary
from services.application_errors import ApplicationError, NotFoundError
from services.undo_port import UndoService
from viewmodels.app_state import AcademicState


class UndoViewModel:
    """Display available service actions and submit one undo request at a time."""

    def __init__(
        self, service: UndoService, *, academic_state: AcademicState | None = None
    ) -> None:
        self._service = service
        self._academic_state = academic_state
        self._command_lock = Lock()
        self.available_actions: tuple[UndoSummary, ...] = ()
        self.recent_undo_id: int | None = None
        self.last_undo: UndoReceipt | None = None
        self.is_loading = False
        self.is_undoing = False
        self.list_error: str | None = None
        self.undo_error: str | None = None
        self._unsubscribe = (
            academic_state.subscribe_undo_available(self.offer_undo)
            if academic_state is not None
            else None
        )

    def close(self) -> None:
        """Unsubscribe when leaving the account's shared undo interface."""
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None

    def offer_undo(self, undo_id: int | None) -> None:
        """Show a reference from a confirmed mutation and refresh service-owned labels."""
        if undo_id is not None:
            self.recent_undo_id = undo_id
            self.load_available()

    def load_available(self) -> bool:
        """Retrieve the service's available actions, including after application restart."""
        if not self._command_lock.acquire(blocking=False):
            return False
        try:
            return self._load_available()
        finally:
            self._command_lock.release()

    def undo(self, undo_id: int) -> UndoReceipt | None:
        """Execute a selected action through the service and refresh after confirmation."""
        if not self._command_lock.acquire(blocking=False):
            return None
        self.is_undoing = True
        self.undo_error = None
        try:
            if type(undo_id) is not int or undo_id <= 0:
                self.undo_error = "Choose an available undo action."
                return None
            try:
                receipt = self._service.undo(undo_id)
            except NotFoundError:
                self.undo_error = "This undo action is no longer available."
                self._remove_action(undo_id)
                return None
            except ApplicationError as error:
                self.undo_error = str(error)
                return None

            self.last_undo = receipt
            self._remove_action(receipt.undo_id)
            if self._academic_state is not None:
                self._academic_state.notify_undo_applied(receipt)
            self._load_available()
            return receipt
        finally:
            self.is_undoing = False
            self._command_lock.release()

    def _load_available(self) -> bool:
        self.is_loading = True
        self.list_error = None
        offered = self.recent_undo_id
        try:
            actions = tuple(self._service.list_available_undo())
        except ApplicationError as error:
            self.list_error = str(error)
            return False
        finally:
            self.is_loading = False

        self.available_actions = actions
        if self.recent_undo_id == offered and not any(
            action.undo_id == offered for action in actions
        ):
            self.recent_undo_id = None
        return True

    def _remove_action(self, undo_id: int) -> None:
        self.available_actions = tuple(
            action for action in self.available_actions if action.undo_id != undo_id
        )
        if self.recent_undo_id == undo_id:
            self.recent_undo_id = None
