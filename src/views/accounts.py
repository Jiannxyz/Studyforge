"""First-run and sign-in presentation for the production desktop shell."""

from collections.abc import Callable
from threading import Lock

import flet as ft

from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from services.application_errors import ApplicationError
from views.ui import (
    EDITORIAL,
    EMBER,
    GAP,
    HERO_TEXT,
    NAVY,
    brand,
    button_style,
    feedback,
    muted,
    panel,
    secret_field,
    text_field,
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
    progress = ft.ProgressBar(visible=False)
    submit_button = ft.Button(
        "Create administrator" if setup else "Sign in",
        bgcolor=ft.Colors.PRIMARY,
        color=ft.Colors.ON_PRIMARY,
        style=button_style(),
        height=48,
    )
    lock = Lock()

    def show_message(value: str = "") -> None:
        message.value = value
        message.visible = bool(value)
        form.update()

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
            username,
            name,
            password,
            again,
            submit_button,
            message,
            progress,
            *(
                [muted("Use at least 12 characters and avoid commonly used passwords.")]
                if setup
                else []
            ),
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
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
    card = panel(brand_lockup, form)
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
