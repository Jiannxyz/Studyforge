"""StudyForge desktop entry point."""

import flet as ft

from app_info import APP_NAME, VERSION
from app_logging import desktop_log
from desktop_lifecycle import AccountFactory, DesktopLifecycle, DesktopPhase
from security.accounts import build_accounts
from services.course_port import CourseService
from viewmodels.courses import CoursesViewModel
from views.accounts import build_account_view
from views.courses import build_courses_view


def show_courses(page: ft.Page, course_service: CourseService) -> None:
    """Mount Courses using the service supplied by the application's access flow."""
    page.add(build_courses_view(CoursesViewModel(course_service)))


def main(page: ft.Page, *, account_factory: AccountFactory | None = None) -> None:
    """Start the desktop shell and show its startup status."""
    page.title = APP_NAME
    lifecycle = DesktopLifecycle(account_factory)
    lifecycle.start()
    title = ft.Text(f"{APP_NAME} {VERSION}")
    if lifecycle.phase is DesktopPhase.STARTUP_FAILED:
        page.add(title, ft.Text(lifecycle.error))
        return

    content = ft.Column(expand=True)

    def disconnect(event: ft.ControlEvent) -> None:
        lifecycle.sign_out()

    def sign_out(event: ft.ControlEvent) -> None:
        lifecycle.sign_out()
        render()

    def render() -> None:
        workspace = lifecycle.workspace
        if lifecycle.phase is DesktopPhase.STARTUP_FAILED:
            body = [ft.Text(lifecycle.error)]
        elif workspace is None:
            body = [build_account_view(lifecycle, render)]
        else:
            body = [ft.Button("Sign out", on_click=sign_out), build_courses_view(workspace.courses)]
        content.controls = body
        page.update()

    page.on_disconnect = disconnect
    page.add(title, content)
    render()


def production_main(page: ft.Page) -> None:
    """Start the packaged desktop app with the concrete account factory."""
    main(page, account_factory=build_accounts)


if __name__ == "__main__":
    with desktop_log():
        ft.run(production_main)
