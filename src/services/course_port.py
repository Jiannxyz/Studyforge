"""Course operations consumed by the Courses ViewModel."""

from typing import Protocol

from services.academic_contracts import CourseDraft, CourseView, DeleteReceipt, Saved


class CourseService(Protocol):
    """Interface for saving and finding courses through the application service."""

    def create_course(self, draft: CourseDraft) -> Saved[CourseView]:
        """Save a course and return the record with its generated ID."""
        ...

    def update_course(self, course_id: int, draft: CourseDraft) -> Saved[CourseView]:
        """Update an eligible course and return the persisted record."""
        ...

    def list_courses(self, search: str = "") -> list[CourseView]:
        """List active courses matching a case-insensitive code or name search.

        Order results by code then ID. An empty search lists all active courses
        available in the service's current context. No matches return an empty list.
        """
        ...

    def get_course(self, course_id: int) -> CourseView:
        """Return a course available in the service's current context."""
        ...

    def delete_course(self, course_id: int) -> DeleteReceipt:
        """Remove an eligible course and return its reference for shared undo."""
        ...
