"""First-run and sign-in presentation for the production desktop shell."""

from collections.abc import Callable
from threading import Lock

import flet as ft

from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from services.account_port import RegistrationUnavailableError, StudentRegistration
from services.application_errors import ApplicationError
from views.about import build_about_view
from views.ui import (
    EDITORIAL,
    EMBER,
    GAP,
    HERO_TEXT,
    NAVY,
    brand,
    button,
    button_style,
    feedback,
    muted,
    panel,
    secret_field,
    text_field,
)

_PASSWORD_GUIDANCE = (
    "Use at least 12 characters and at most 1,024 UTF-8 bytes. Avoid commonly used passwords."
)


def build_account_view(
    lifecycle: DesktopLifecycle,
    change_route: Callable[[], None],
    *,
    signed_in: Callable[[str], None] | None = None,
) -> ft.Container:
    """Collect account input and delegate decisions to the configured account service."""
    setup = lifecycle.phase is DesktopPhase.FIRST_RUN_SETUP
    username = text_field(
        label="Username", max_length=64, autofocus=True, prefix_icon=ft.Icons.PERSON_OUTLINE
    )
    name = text_field(label="Display name", visible=setup, max_length=100)
    password = secret_field("Password", icon=ft.Icons.LOCK_OUTLINE)
    again = secret_field("Confirm password")
    again.visible = setup
    message = feedback(lifecycle.error)
    notice = muted("")
    notice.visible = False
    policy_error = feedback()
    registration_help = muted("Contact your StudyForge administrator for an account.")
    progress = ft.ProgressBar(visible=False)
    submit_button = ft.Button(
        "Create administrator" if setup else "Sign in",
        bgcolor=ft.Colors.PRIMARY,
        color=ft.Colors.ON_PRIMARY,
        style=button_style(),
        height=48,
    )
    lock = Lock()

    def show_about() -> None:
        if not lock.acquire(blocking=False):
            return
        try:
            password.value = again.value = ""
            entry.content = ft.Column(
                [
                    button(
                        "Back to setup" if setup else "Back to sign-in",
                        show_account,
                        icon=ft.Icons.ARROW_BACK,
                    ),
                    build_about_view(public=True),
                ],
                spacing=GAP,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
            entry.update()
        finally:
            lock.release()

    def show_account() -> None:
        refresh_registration()
        entry.content = form
        entry.update()

    def registration_finished() -> None:
        notice.value = "Student account created. Sign in to continue."
        notice.visible = True
        message.visible = False
        show_account()

    def registration_unavailable(error: str) -> None:
        message.value = error
        message.visible = True
        notice.visible = False
        show_account()

    def refresh_registration() -> bool:
        enabled = False
        policy_error.visible = False
        if not setup:
            try:
                enabled = lifecycle.student_registration_available()
            except ApplicationError as error:
                policy_error.value = str(error)
                policy_error.visible = True
        registration_button.visible = enabled
        registration_help.visible = not setup and not enabled
        return enabled

    def show_registration() -> None:
        if not lock.acquire(blocking=False):
            return
        try:
            if not refresh_registration():
                form.update()
                return
            password.value = ""
            notice.visible = False
            message.visible = False
            entry.content = build_student_registration_view(
                back_to_sign_in=show_account,
                on_registered=registration_finished,
                on_unavailable=registration_unavailable,
                register=lifecycle.register_student,
            )
            entry.update()
        finally:
            lock.release()

    def show_message(value: str = "") -> None:
        message.value = value
        message.visible = bool(value)
        form.update()

    def submit(_: ft.ControlEvent) -> None:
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
            notice.visible = False
            show_message()
            accounts = lifecycle.accounts
            if accounts is None:
                show_message("The StudyForge account service is unavailable.")
                return
            if setup:
                if supplied != confirmation:
                    show_message("Enter the same password in both fields.")
                    return
                accounts.create_first_administrator(
                    username=username.value or "", display_name=name.value or "", password=supplied
                )
                lifecycle.refresh_entry()
            else:
                accounts.sign_in(username=username.value or "", password=supplied)
                if lifecycle.open_workspace() is None:
                    show_message(lifecycle.error or "The workspace is unavailable.")
                    return
                if signed_in is not None:
                    signed_in((username.value or "").strip())
            changed = True
            change_route()
        except ApplicationError as error:
            show_message(str(error))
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
    registration_button = button(
        "Create Student account", show_registration, icon=ft.Icons.PERSON_ADD_OUTLINED
    )
    refresh_registration()
    form = ft.Column(
        [
            ft.Text(
                "Create the first administrator" if setup else "Sign in",
                theme_style=ft.TextThemeStyle.TITLE_LARGE,
                color=ft.Colors.SECONDARY,
                semantics_label="First-run setup" if setup else "Sign in",
            ),
            muted(
                "Set up this installation with a local administrator account."
                if setup
                else "Open your StudyForge workspace."
            ),
            notice,
            username,
            name,
            *([muted(_PASSWORD_GUIDANCE)] if setup else []),
            password,
            again,
            submit_button,
            message,
            progress,
            registration_button,
            registration_help,
            policy_error,
            *(
                [muted("Forgot your password? Ask your StudyForge administrator to reset it.")]
                if not setup
                else []
            ),
            button("About StudyForge", show_about, icon=ft.Icons.INFO_OUTLINE),
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    entry = ft.Container(form)
    return _entry_layout(entry)


def build_student_registration_view(
    *,
    back_to_sign_in: Callable[[], None],
    on_registered: Callable[[], None],
    on_unavailable: Callable[[str], None],
    register: Callable[[StudentRegistration], None],
) -> ft.Column:
    """Collect Student credentials and submit the backend's typed registration request."""
    display_name = text_field(label="Display name", autofocus=True)
    username = text_field(label="Username", prefix_icon=ft.Icons.PERSON_OUTLINE)
    password = secret_field("Password", icon=ft.Icons.LOCK_OUTLINE)
    confirmation = secret_field("Confirm password")
    message = feedback()
    progress = ft.ProgressBar(visible=False)
    fields = (display_name, username, password, confirmation)
    lock = Lock()

    def back() -> None:
        if lock.acquire(blocking=False):
            try:
                password.value = confirmation.value = ""
                back_to_sign_in()
            finally:
                lock.release()

    def show_error(value: str) -> None:
        message.value = value
        message.visible = True
        form.update()

    def submit(_: ft.ControlEvent) -> None:
        if not lock.acquire(blocking=False):
            return
        completed = False
        try:
            name = (display_name.value or "").strip()
            handle = (username.value or "").strip()
            supplied = password.value or ""
            repeated = confirmation.value or ""
            password.value = confirmation.value = ""
            if not all((name, handle, supplied, repeated)):
                show_error("Complete all four fields.")
                return
            if supplied != repeated:
                show_error("Enter the same password in both password fields.")
                return

            message.visible = False
            progress.visible = True
            for control in interactive:
                control.disabled = True
            form.update()
            register(StudentRegistration(display_name=name, username=handle, password=supplied))
            completed = True
            on_registered()
        except RegistrationUnavailableError as error:
            completed = True
            on_unavailable(str(error))
        except ApplicationError as error:
            show_error(str(error))
        finally:
            if progress.visible and not completed:
                progress.visible = False
                for control in interactive:
                    control.disabled = False
                form.update()
            lock.release()

    submit_button = ft.Button(
        "Create Student account",
        style=button_style(
            bgcolor={
                ft.ControlState.DISABLED: ft.Colors.SURFACE_CONTAINER_HIGHEST,
                ft.ControlState.DEFAULT: ft.Colors.PRIMARY,
            },
            color={
                ft.ControlState.DISABLED: ft.Colors.ON_SURFACE_VARIANT,
                ft.ControlState.DEFAULT: ft.Colors.ON_PRIMARY,
            },
        ),
        height=48,
        on_click=submit,
    )
    back_button = button("Back to sign-in", back, icon=ft.Icons.ARROW_BACK)
    interactive = (*fields, submit_button, back_button)
    confirmation.on_submit = submit
    form = ft.Column(
        [
            ft.Text(
                "Create Student account",
                theme_style=ft.TextThemeStyle.TITLE_LARGE,
                color=ft.Colors.SECONDARY,
            ),
            display_name,
            username,
            muted(_PASSWORD_GUIDANCE),
            password,
            confirmation,
            submit_button,
            message,
            progress,
            back_button,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    return form


def _entry_layout(content: ft.Control) -> ft.Container:
    """Apply the prototype's branded card and wide-screen cover to an entry view."""
    brand_lockup = ft.Container(
        ft.Column(
            [brand("crest", size=76), brand("wordmark", size=19)],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
        ),
        bgcolor="#F6F7FB",
        border_radius=16,
        padding=20,
    )
    card = panel(brand_lockup, content)
    card.width = 460
    card.border_radius = 24
    cover = ft.Container(
        ft.Column(
            [
                brand("crest", light_ink=True, size=146),
                brand("wordmark", light_ink=True, size=25),
                ft.Text(
                    "See what needs your attention, plan your study time, "
                    "and track your progress as you practise.",
                    font_family=EDITORIAL,
                    size=17,
                    color=HERO_TEXT,
                    width=310,
                ),
            ],
            spacing=22,
            horizontal_alignment=ft.CrossAxisAlignment.START,
            alignment=ft.MainAxisAlignment.CENTER,
        ),
        bgcolor=NAVY,
        gradient=ft.LinearGradient(
            begin=ft.Alignment.TOP_RIGHT,
            end=ft.Alignment.BOTTOM_LEFT,
            colors=["#1C1570", NAVY, "#3A1B2F"],
        ),
        border_radius=24,
        border=ft.Border(bottom=ft.BorderSide(4, EMBER)),
        padding=36,
        height=610,
        visible=False,
        expand=True,
    )

    def resize(event: ft.LayoutSizeChangeEvent) -> None:
        wide = event.width >= 900
        if cover.visible != wide:
            cover.visible = wide
            cover.update()

    return ft.Container(
        ft.Row(
            [cover, ft.Container(card, alignment=ft.Alignment.CENTER, expand=True)],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=GAP,
        ),
        alignment=ft.Alignment.CENTER,
        on_size_change=resize,
    )
