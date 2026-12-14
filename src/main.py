"""StudyForge desktop entry point."""

import os
import sys
from pathlib import Path

import flet as ft

from app_info import APP_NAME, VERSION
from app_logging import desktop_log
from data.paths import recording_folder
from desktop_lifecycle import AccountFactory, DesktopLifecycle, DesktopPhase
from security.accounts import build_accounts
from security.authentication import SessionUnavailableError
from services.application_errors import ApplicationError
from services.course_port import CourseService
from viewmodels.courses import CoursesViewModel
from viewmodels.profile import ProfileViewModel
from views.about import build_about_view
from views.academic import build_assessments_view, build_topics_view
from views.accounts import build_account_view
from views.administration import build_administration_view, build_advising_view, build_audit_view
from views.ai_assistant import build_ai_assistant
from views.courses import build_courses_view
from views.dashboard import build_dashboard_view
from views.planning import build_planner_view, build_sessions_view
from views.settings import build_settings_view, build_undo_view
from views.shell import Route, WorkspaceShell
from views.ui import PADDING, apply_theme, glass_backdrop

ASSETS = Path(__file__).resolve().with_name("assets")


def show_courses(page: ft.Page, course_service: CourseService) -> None:
    """Mount Courses using the service supplied by the application's access flow."""
    page.add(build_courses_view(CoursesViewModel(course_service)))


def main(page: ft.Page, *, account_factory: AccountFactory | None = None) -> None:
    """Start the desktop shell and show its startup status."""
    page.title = APP_NAME
    if sys.platform == "win32":
        page.window.icon = str(ASSETS / "brand" / "studyforge.ico")
    page.padding = 0
    page.spacing = 0
    page.horizontal_alignment = ft.CrossAxisAlignment.STRETCH
    apply_theme(page)
    lifecycle = DesktopLifecycle(account_factory)
    lifecycle.start()
    title = ft.Text(f"{APP_NAME} {VERSION}", theme_style=ft.TextThemeStyle.TITLE_MEDIUM)
    if lifecycle.phase is DesktopPhase.STARTUP_FAILED:
        page.add(title, ft.Text(lifecycle.error))
        return

    entry_header = ft.Container(title, padding=PADDING, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW)
    content = ft.Column(expand=True, spacing=0)
    shell: WorkspaceShell | None = None
    username = ""

    def set_username(value: str) -> None:
        nonlocal username
        username = value

    def clear_workspace() -> None:
        nonlocal shell, username
        if shell is not None:
            shell.close()
            shell = None
        username = ""
        page.theme_mode = ft.ThemeMode.SYSTEM

    def disconnect(event: ft.ControlEvent) -> None:
        clear_workspace()
        lifecycle.sign_out()

    def sign_out() -> None:
        clear_workspace()
        lifecycle.sign_out()
        render()

    def session_error(error: ApplicationError) -> bool:
        if not isinstance(error, SessionUnavailableError):
            return False
        clear_workspace()
        lifecycle.require_sign_in(str(error))
        render()
        return True

    def resize(_: ft.ControlEvent) -> None:
        if shell is not None:
            shell.resize()
            page.update()

    def reconnect(_: ft.ControlEvent) -> None:
        if shell is None and lifecycle.workspace is None:
            render()

    def render() -> None:
        nonlocal shell
        workspace = lifecycle.workspace
        accounts = lifecycle.accounts
        if lifecycle.phase is DesktopPhase.STARTUP_FAILED:
            body = [ft.Text(lifecycle.error)]
        elif workspace is None or accounts is None:
            form = build_account_view(lifecycle, render, signed_in=set_username)
            body = [
                glass_backdrop(
                    ft.Container(
                        ft.Column(
                            [form],
                            scroll=ft.ScrollMode.AUTO,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        alignment=ft.Alignment.TOP_CENTER,
                        padding=12,
                    )
                )
            ]
        else:
            try:
                permissions = accounts.current_permissions()
            except ApplicationError as error:
                if session_error(error):
                    return
                clear_workspace()
                lifecycle.require_sign_in(str(error))
                render()
                return
            routes = (
                Route(
                    "dashboard",
                    "Dashboard",
                    ft.Icons.DASHBOARD_OUTLINED,
                    "dashboard:read",
                    lambda ctx: build_dashboard_view(ctx, workspace.dashboard),
                ),
                Route(
                    "courses",
                    "Courses",
                    ft.Icons.SCHOOL_OUTLINED,
                    "course:read",
                    lambda ctx: build_courses_view(workspace.courses, ctx=ctx),
                ),
                Route(
                    "topics",
                    "Topics",
                    ft.Icons.MENU_BOOK_OUTLINED,
                    "topic:read",
                    lambda ctx: build_topics_view(ctx, workspace),
                ),
                Route(
                    "assessments",
                    "Assessments",
                    ft.Icons.ASSIGNMENT_OUTLINED,
                    "assessment:read",
                    lambda ctx: build_assessments_view(ctx, workspace),
                ),
                Route(
                    "planner",
                    "Study planner",
                    ft.Icons.CALENDAR_MONTH_OUTLINED,
                    "session:read",
                    lambda ctx: build_planner_view(ctx, workspace),
                ),
                Route(
                    "sessions",
                    "Study sessions",
                    ft.Icons.SCHEDULE_OUTLINED,
                    "session:read",
                    lambda ctx: build_sessions_view(ctx, workspace),
                ),
                Route(
                    "settings",
                    "Settings",
                    ft.Icons.SETTINGS_OUTLINED,
                    "preferences:read",
                    lambda ctx: build_settings_view(ctx, workspace.settings),
                ),
                Route(
                    "undo",
                    "Undo",
                    ft.Icons.UNDO,
                    "undo:read",
                    lambda ctx: build_undo_view(ctx, workspace.undo),
                ),
                Route(
                    "accounts",
                    "Accounts",
                    ft.Icons.MANAGE_ACCOUNTS_OUTLINED,
                    "account:manage",
                    lambda ctx: build_administration_view(ctx, accounts),
                ),
                Route(
                    "advising",
                    "Academic advising",
                    ft.Icons.GROUP_OUTLINED,
                    "advising:read",
                    lambda ctx: build_advising_view(ctx, workspace),
                ),
                Route(
                    "audit",
                    "Audit records",
                    ft.Icons.FACT_CHECK_OUTLINED,
                    "audit:read",
                    lambda ctx: build_audit_view(ctx, accounts),
                ),
                Route(
                    "about", "About", ft.Icons.INFO_OUTLINE, None, lambda ctx: build_about_view()
                ),
            )
            if (assistant := workspace.ai) is not None:
                routes = (
                    *routes[:-1],
                    Route(
                        "ai",
                        "AI Study Assistant",
                        ft.Icons.AUTO_AWESOME,
                        "topic:read",
                        lambda ctx: build_ai_assistant(ctx, assistant),
                    ),
                    routes[-1],
                )
            shell = WorkspaceShell(
                page,
                workspace,
                routes,
                username=username,
                profile=ProfileViewModel(accounts),
                permissions=permissions,
                read_permissions=accounts.current_permissions,
                session_error=session_error,
                sign_out=sign_out,
            )
            body = [shell.control]
        entry_header.visible = shell is None
        content.controls = body
        page.update()
        if shell is not None:
            shell.start_monitor()

    page.on_disconnect = disconnect
    page.on_connect = reconnect
    page.on_resize = resize
    page.add(entry_header, content)
    render()


def production_main(page: ft.Page) -> None:
    """Start the packaged desktop app with the concrete account factory."""
    main(page, account_factory=build_accounts)


def launch(arguments: list[str]) -> None:
    """Resolve packaged assets and optional recording storage before opening any files."""
    if arguments in (["--new-demo"], ["--resume-demo"]):
        try:
            folder = recording_folder(fresh=arguments == ["--new-demo"])
        except (OSError, ValueError):

            def unavailable(page: ft.Page) -> None:
                page.title = APP_NAME
                page.add(
                    ft.Text(
                        "Could not open the recording. Check your storage or use Start fresh demo."
                    )
                )

            ft.run(unavailable, assets_dir=str(ASSETS))
            return
        os.environ["FLET_APP_STORAGE_DATA"] = str(folder)
    with desktop_log():
        ft.run(production_main, assets_dir=str(ASSETS))


if __name__ == "__main__":
    launch(sys.argv[1:])
