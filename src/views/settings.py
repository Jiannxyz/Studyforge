"""Study preferences and durable undo presentation."""

import flet as ft

from viewmodels.settings import SettingsViewModel
from viewmodels.undo import UndoViewModel
from views.ui import (
    GAP,
    ScreenContext,
    actions,
    button,
    dropdown,
    feedback,
    heading,
    muted,
    panel,
    section_title,
    show_form,
    text_field,
    whole_number,
)


def build_settings_view(ctx: ScreenContext, vm: SettingsViewModel) -> ft.Column:
    """Edit and explicitly apply persisted study preferences."""
    budget = text_field(label="Daily study budget (minutes)", keyboard_type=ft.KeyboardType.NUMBER)
    appearance = dropdown(
        "Appearance", ((mode, mode.title()) for mode in ("system", "light", "dark"))
    )
    error = feedback()
    editable = ctx.permits("preferences:write")
    budget.disabled = appearance.disabled = not editable

    def render() -> None:
        budget.value = str(vm.daily_budget_minutes)
        appearance.value = vm.theme
        error.value = vm.load_error or vm.save_error or ""
        error.visible = bool(error.value)

    def load() -> None:
        vm.load_preferences()
        render()

    def reset() -> None:
        vm.reset_to_defaults()
        render()

    def save() -> None:
        vm.daily_budget_minutes = whole_number(budget.value, "daily budget")
        if appearance.value in ("system", "light", "dark"):
            vm.theme = appearance.value
        if vm.save_preferences() is not None:
            ctx.notify("Preferences saved.")
        render()

    load()
    last_confirmed = vm.confirmed_preferences

    def sync_confirmed_preferences() -> None:
        nonlocal last_confirmed
        current = vm.confirmed_preferences
        if budget.value == str(last_confirmed.daily_budget_minutes):
            budget.value = str(current.daily_budget_minutes)
        if current.theme != last_confirmed.theme:
            appearance.value = current.theme
        last_confirmed = current

    ctx.watch(sync_confirmed_preferences)
    controls = [
        button("Reload saved preferences", lambda: ctx.run(load)),
    ]
    if editable:
        controls[0:0] = [
            button("Save preferences", lambda: ctx.run(save), primary=True),
            button("Reset form to defaults", lambda: ctx.run(reset)),
        ]
    picture = ctx.profile_picture_panel()
    picture.col = {"xs": 12, "md": 5}
    return ft.Column(
        [
            heading("Settings"),
            ft.ResponsiveRow(
                [
                    panel(
                        section_title("Study preferences", ft.Icons.TUNE),
                        budget,
                        appearance,
                        muted("Set a budget from 0 to 1,440 minutes. Save to apply your changes."),
                        error,
                        actions(*controls),
                        col={"xs": 12, "md": 7},
                    ),
                    picture,
                ],
                spacing=GAP,
                run_spacing=GAP,
            ),
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


def build_undo_view(ctx: ScreenContext, vm: UndoViewModel) -> ft.Column:
    """Show persisted reversal actions and request an explicit confirmation."""
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def review(undo_id: int, label: str) -> None:
        def undo() -> str | None:
            receipt = vm.undo(undo_id)
            render()
            if receipt is None:
                return vm.undo_error or "The action could not be restored."
            ctx.notify("Previous state restored.")
            return None

        show_form(ctx, "Confirm undo", [ft.Text(label)], undo, submit_label="Restore")

    def render() -> None:
        body.controls = [
            feedback(vm.list_error),
            feedback(vm.undo_error),
            *[
                panel(
                    section_title(f"{item.action_label} · {item.record_label}"),
                    muted(item.performed_at.astimezone().strftime("%d %b %Y, %H:%M")),
                    *(
                        [
                            actions(
                                button(
                                    "Review undo",
                                    lambda item=item: ctx.run(
                                        lambda: review(item.undo_id, item.record_label)
                                    ),
                                )
                            )
                        ]
                        if ctx.permits("undo:apply")
                        else []
                    ),
                )
                for item in vm.available_actions
            ],
        ]
        if not vm.available_actions and vm.list_error is None:
            body.controls.append(muted("No reversible actions available."))

    def refresh() -> None:
        vm.load_available()
        render()

    refresh()
    ctx.watch(render)
    return ft.Column(
        [
            heading("Undo"),
            muted("Review reversible changes and restore a previous state."),
            actions(button("Refresh", lambda: ctx.run(refresh), icon=ft.Icons.REFRESH)),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
