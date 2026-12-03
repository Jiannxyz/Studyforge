"""StudyForge desktop entry point."""

import flet as ft

from app_info import APP_NAME, VERSION
from services.course_port import CourseService
from viewmodels.courses import CoursesViewModel
from views.courses import build_courses_view


def show_courses(page: ft.Page, course_service: CourseService) -> None:
    """Mount Courses using the service supplied by the application's access flow."""
    page.add(build_courses_view(CoursesViewModel(course_service)))


def main(page: ft.Page) -> None:
    """Display the project name and development version."""
    page.title = APP_NAME
    page.add(ft.Text(f"{APP_NAME} {VERSION}"))


if __name__ == "__main__":
    ft.run(main)
