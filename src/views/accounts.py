"""First-run and sign-in presentation for the production desktop shell."""

from collections.abc import Callable
from threading import Lock

import flet as ft

from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from services.application_errors import ApplicationError


def build_account_view(lifecycle: DesktopLifecycle, change_route: Callable[[], None]) -> ft.Column:
    """Collect account input and delegate decisions to the configured account service."""
    setup = lifecycle.phase is DesktopPhase.FIRST_RUN_SETUP
    username = ft.TextField(label="Username", max_length=64)
    name = ft.TextField(label="Display name", visible=setup, max_length=100)
    password = ft.TextField(label="Password", password=True)
    again = ft.TextField(label="Confirm password", password=True, visible=setup)
    feedback = ft.Text(lifecycle.error or "", color=ft.Colors.ERROR)
    lock = Lock()

    def submit(event: ft.ControlEvent) -> None:
        if not lock.acquire(blocking=False):
            return
        try:
            supplied = password.value or ""
            confirmation = again.value or ""
            password.value = ""
            again.value = ""
            form.update()
            accounts = lifecycle.accounts
            if accounts is None:
                feedback.value = "The StudyForge account service is unavailable."
                form.update()
                return
            if setup:
                if supplied != confirmation:
                    feedback.value = "Enter the same password in both fields."
                    form.update()
                    return
                accounts.create_first_administrator(
                    username=username.value or "", display_name=name.value or "", password=supplied
                )
                lifecycle.refresh_entry()
            else:
                accounts.sign_in(username=username.value or "", password=supplied)
                if lifecycle.open_workspace() is None:
                    feedback.value = lifecycle.error or "The workspace is unavailable."
                    form.update()
                    return
            change_route()
        except ApplicationError as error:
            feedback.value = str(error)
            form.update()
        finally:
            lock.release()

    form = ft.Column(
        [
            ft.Text(
                "Create the first administrator" if setup else "Sign in",
                theme_style=ft.TextThemeStyle.TITLE_LARGE,
            ),
            username,
            name,
            password,
            again,
            ft.Button("Create administrator" if setup else "Sign in", on_click=submit),
            feedback,
        ],
        width=460,
    )
    return form
