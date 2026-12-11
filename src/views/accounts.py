"""First-run and sign-in presentation for the production desktop shell."""

from collections.abc import Callable
from threading import Lock

import flet as ft

from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from services.application_errors import ApplicationError
from views.ui import GAP, heading, muted, secret_field, text_field


def build_account_view(
    lifecycle: DesktopLifecycle,
    change_route: Callable[[], None],
    *,
    signed_in: Callable[[str], None] | None = None,
) -> ft.Column:
    """Collect account input and delegate decisions to the configured account service."""
    setup = lifecycle.phase is DesktopPhase.FIRST_RUN_SETUP
    username = text_field(label="Username", max_length=64, autofocus=True)
    name = text_field(label="Display name", visible=setup, max_length=100)
    password = secret_field("Password")
    again = secret_field("Confirm password")
    again.visible = setup
    feedback = ft.Text(lifecycle.error or "", color=ft.Colors.ERROR)
    progress = ft.ProgressBar(visible=False)
    submit_button = ft.Button("Create administrator" if setup else "Sign in")
    lock = Lock()

    def submit(event: ft.ControlEvent) -> None:
        if not lock.acquire(blocking=False):
            return
        changed = False
        try:
            supplied = password.value or ""
            confirmation = again.value or ""
            password.value = ""
            again.value = ""
            submit_button.disabled = True
            progress.visible = True
            feedback.value = ""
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
                if signed_in is not None:
                    signed_in((username.value or "").strip())
            changed = True
            change_route()
        except ApplicationError as error:
            feedback.value = str(error)
            form.update()
        finally:
            if not changed:
                submit_button.disabled = False
                progress.visible = False
                form.update()
            lock.release()

    submit_button.on_click = submit
    if setup:
        again.on_submit = submit
    else:
        password.on_submit = submit
    form = ft.Column(
        [
            heading("Create the first administrator" if setup else "Sign in"),
            username,
            name,
            password,
            again,
            submit_button,
            feedback,
            progress,
            *(
                [muted("Use at least 12 characters and avoid commonly used passwords.")]
                if setup
                else []
            ),
        ],
        width=460,
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    return form
