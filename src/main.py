"""StudyForge desktop entry point."""

import flet as ft

from app_info import APP_NAME, VERSION
from desktop_lifecycle import DesktopLifecycle
from services.course_port import CourseService
from viewmodels.courses import CoursesViewModel
from views.courses import build_courses_view


def show_courses(page: ft.Page, course_service: CourseService) -> None:
    """Mount Courses using the service supplied by the application's access flow."""
    page.add(build_courses_view(CoursesViewModel(course_service)))


def main(page: ft.Page) -> None:
    """Start the desktop shell and show its startup status."""
    page.title = APP_NAME
    lifecycle = DesktopLifecycle()
    lifecycle.start()
    page.add(ft.Text(f"{APP_NAME} {VERSION}"), ft.Text(lifecycle.error))


if __name__ == "__main__":
    ft.run(main)
