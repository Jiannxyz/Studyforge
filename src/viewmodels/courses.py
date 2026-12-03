"""Presentation state for listing, searching, and creating courses."""

from services.academic_contracts import CourseDraft, CourseView, Saved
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
        self.search = ""
        self.has_loaded = False
        self.is_loading = False
        self.is_saving = False
        self.list_error: str | None = None
        self.save_error: str | None = None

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

    def create_course(
        self, code: str, name: str, description: str = ""
    ) -> Saved[CourseView] | None:
        """Save a validated draft and refresh the last confirmed search.

        Return the save receipt even if the subsequent list refresh fails.
        """
        self.save_error = None
        self.is_saving = True
        try:
            draft = CourseDraft(code=code, name=name, description=description)
            saved = self._service.create_course(draft)
        except ApplicationError as exc:
            self.save_error = str(exc)
            return None
        finally:
            self.is_saving = False

        if self._academic_state is not None:
            self._academic_state.notify(AcademicChange.COURSE_CREATED)
        self.load_courses()
        return saved
