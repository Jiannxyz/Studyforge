"""Presentation state for listing, searching, and editing courses."""

from collections.abc import Callable

from services.academic_contracts import (
    CourseDraft,
    CourseView,
    DeleteReceipt,
    Saved,
    UndoEntity,
    UndoReceipt,
)
from services.application_errors import ApplicationError
from services.course_port import CourseService
from viewmodels.app_state import AcademicChange, AcademicState


class CoursesViewModel:
    """Run synchronous course commands through an injected application service.

    The caller runs commands sequentially. Rows and search describe the last
    successful list response, while list and save errors describe each action.
    """

    def __init__(
        self, service: CourseService, *, academic_state: AcademicState | None = None
    ) -> None:
        self._service = service
        self._academic_state = academic_state
        self.courses: tuple[CourseView, ...] = ()
        self.selected_course: CourseView | None = None
        self.last_deleted: DeleteReceipt | None = None
        self.search = ""
        self.has_loaded = False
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
        """Unsubscribe from undo refreshes when the courses view closes."""
        if self._unsubscribe_undo is not None:
            self._unsubscribe_undo()

    def _refresh_after_undo(self, receipt: UndoReceipt) -> None:
        if self.has_loaded and receipt.affects(UndoEntity.COURSE):
            self.load_courses()
        if self.selected_course is not None and receipt.affects(
            UndoEntity.COURSE, self.selected_course.course_id
        ):
            self.load_course(self.selected_course.course_id)

    @property
    def is_empty(self) -> bool:
        """Indicate that the last successful list contains no courses."""
        return self.has_loaded and not self.courses

    def load_courses(self, search: str | None = None) -> bool:
        """Load a search or refresh the current query, returning whether it succeeded."""
        query = self.search if search is None else search
        self.list_error = None
        self.is_loading = True
        try:
            courses = tuple(self._service.list_courses(query))
        except ApplicationError as exc:
            self.list_error = str(exc)
            return False
        finally:
            self.is_loading = False

        self.courses = courses
        self.search = query
        self.has_loaded = True
        return True

    def load_course(self, course_id: int) -> CourseView | None:
        """Load course details, preserving the last confirmed selection if loading fails."""
        self.detail_error = None
        self.is_loading_detail = True
        try:
            course = self._service.get_course(course_id)
        except ApplicationError as exc:
            self.detail_error = str(exc)
            return None
        finally:
            self.is_loading_detail = False

        self.selected_course = course
        return course

    def create_course(
        self, code: str, name: str, description: str = ""
    ) -> Saved[CourseView] | None:
        """Save a validated draft and refresh the last confirmed search.

        Return the save receipt even if the subsequent list refresh fails.
        """
        return self._save_course(
            self._service.create_course, AcademicChange.COURSE_CREATED, code, name, description
        )

    def update_course(
        self, course_id: int, code: str, name: str, description: str = ""
    ) -> Saved[CourseView] | None:
        """Submit course edits and publish a change after the service confirms the save."""
        return self._save_course(
            lambda draft: self._service.update_course(course_id, draft),
            AcademicChange.COURSES_CHANGED,
            code,
            name,
            description,
        )

    def _save_course(
        self,
        save: Callable[[CourseDraft], Saved[CourseView]],
        change: AcademicChange,
        code: str,
        name: str,
        description: str,
    ) -> Saved[CourseView] | None:
        self.save_error = None
        self.is_saving = True
        try:
            draft = CourseDraft(code=code, name=name, description=description)
            saved = save(draft)
        except ApplicationError as exc:
            self.save_error = str(exc)
            return None
        finally:
            self.is_saving = False

        if (
            self.selected_course is not None
            and self.selected_course.course_id == saved.record.course_id
        ):
            self.selected_course = saved.record
            self.detail_error = None
        if self._academic_state is not None:
            self._academic_state.notify(change, undo_id=saved.undo_id)
        self.load_courses()
        return saved

    def delete_course(self, course_id: int) -> DeleteReceipt | None:
        """Submit a confirmed delete and return the service's undo reference."""
        self.save_error = None
        self.is_saving = True
        try:
            deleted = self._service.delete_course(course_id)
        except ApplicationError as exc:
            self.save_error = str(exc)
            return None
        finally:
            self.is_saving = False

        self.last_deleted = deleted
        if self.selected_course is not None and self.selected_course.course_id == deleted.record_id:
            self.selected_course = None
            self.detail_error = None
        if self._academic_state is not None:
            self._academic_state.notify(AcademicChange.COURSES_CHANGED, undo_id=deleted.undo_id)
        self.load_courses()
        return deleted
