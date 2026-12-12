"""Shared Flet controls and presentation commands."""

from collections.abc import Callable, Iterable
from datetime import date, datetime, time
from typing import Any, Protocol

import flet as ft

from ml.contracts import LearningRisk, RiskPrediction
from services.ai_port import AITask
from services.application_errors import ApplicationError

GAP = 16
PADDING = 20
RADIUS = 18
COMPACT_WIDTH = 760
BRAND_SURFACE = "#132B42"
QUICK_MOTION_MS = 180
DISPLAY = "Inter"
BODY = "Inter"
MONO = "Spline Sans Mono"
EDITORIAL = "Merriweather"
INK = "#FFFFFF"
RISK_COLORS = {
    LearningRisk.ON_TRACK: ("#D7F5DE", "#174E2A", "#2FB45A"),
    LearningRisk.MODERATE: ("#FBE8B0", "#603D00", "#D9A520"),
    LearningRisk.HIGH: ("#FFDFDF", "#852529", "#D9534F"),
}


class ScreenContext(Protocol):
    """The desktop shell interface available to production views."""

    page: ft.Page
    course_id: int | None
    topic_id: int | None
    ai_task: AITask | None

    def permits(self, permission: str) -> bool:
        """Report whether the current permission snapshot includes the requested action."""
        ...

    def can_open(self, route: str) -> bool:
        """Indicate whether an action should link to an available destination."""
        ...

    def go(
        self,
        route: str,
        *,
        course_id: int | None = None,
        topic_id: int | None = None,
        ai_task: AITask | None = None,
    ) -> None:
        """Navigate to a workspace route with optional course and topic selections."""
        ...

    def run(self, command: Callable[[], None]) -> None:
        """Run a workspace command and handle session-related UI updates."""
        ...

    def watch(self, render: Callable[[], None]) -> None:
        """Register the current screen's callback for shared-state redraws."""
        ...

    def notify(self, message: str) -> None:
        """Show brief feedback in the active workspace."""
        ...

    def set_toolbar(
        self, detail: str, *commands: ft.Control, compact: ft.Control | None = None
    ) -> None:
        """Set supporting text and actions for the active desktop toolbar."""
        ...


def is_dark(page: ft.Page) -> bool:
    """Resolve the current theme choice against the platform brightness."""
    return page.theme_mode == ft.ThemeMode.DARK or (
        page.theme_mode == ft.ThemeMode.SYSTEM and page.platform_brightness == ft.Brightness.DARK
    )


def apply_theme(page: ft.Page, choice: str = "system") -> None:
    """Apply the selected theme using a shared semantic color palette."""
    page.theme_mode = ft.ThemeMode(choice)
    page.fonts = {
        MONO: "fonts/spline-sans-mono.ttf",
        BODY: "fonts/inter.ttf",
        EDITORIAL: "fonts/merriweather.ttf",
    }
    page.theme = _theme(
        ft.ColorScheme(
            primary="#006194",
            on_primary="#FFFFFF",
            primary_container="#DCEEFF",
            on_primary_container="#003351",
            secondary="#43617C",
            on_secondary="#FFFFFF",
            secondary_container="#C1E0FF",
            on_secondary_container="#11334B",
            surface="#F7F9FF",
            surface_container_low="#F1F4FA",
            surface_container_lowest="#FFFFFF",
            surface_container="#EBEEF4",
            surface_container_high="#E5E8EE",
            surface_container_highest="#DFE3E8",
            on_surface="#181C20",
            on_surface_variant="#3F4850",
            outline="#707881",
            outline_variant="#D0D7E2",
            error="#BA1A1A",
            on_error="#FFFFFF",
        ),
        focus="#006194",
    )
    page.dark_theme = _theme(
        ft.ColorScheme(
            primary="#54B3F8",
            on_primary="#00263E",
            primary_container="#132B42",
            on_primary_container="#BAE0FF",
            secondary="#ABCAE9",
            on_secondary="#11334B",
            secondary_container="#213A52",
            on_secondary_container="#CCE5FF",
            surface="#0F1318",
            surface_container_low="#151A22",
            surface_container_lowest="#0B0E13",
            surface_container="#1A202A",
            surface_container_high="#222A36",
            surface_container_highest="#2B3442",
            on_surface="#E2E8F0",
            on_surface_variant="#94A3B8",
            outline="#64748B",
            outline_variant="#252E3D",
            error="#F87171",
            on_error="#450A0A",
        ),
        focus="#54B3F8",
    )
    page.bgcolor = ft.Colors.SURFACE


def _theme(colors: ft.ColorScheme, *, focus: str) -> ft.Theme:
    ink = colors.on_surface
    return ft.Theme(
        color_scheme_seed=BRAND_SURFACE,
        color_scheme=colors,
        font_family=BODY,
        use_material3=True,
        focus_color=focus,
        text_theme=ft.TextTheme(
            headline_small=ft.TextStyle(
                color=ink, font_family=DISPLAY, size=20, weight=ft.FontWeight.W_600
            ),
            title_medium=ft.TextStyle(
                color=ink, font_family=DISPLAY, size=14, weight=ft.FontWeight.W_600
            ),
            title_large=ft.TextStyle(
                color=ink, font_family=DISPLAY, size=16, weight=ft.FontWeight.W_600
            ),
            body_small=ft.TextStyle(color=ink, size=12),
            body_medium=ft.TextStyle(color=ink, size=13),
            body_large=ft.TextStyle(color=ink, size=16),
        ),
        filled_button_theme=ft.FilledButtonTheme(style=button_style()),
        text_button_theme=ft.TextButtonTheme(style=button_style()),
        button_theme=ft.ButtonTheme(
            style=button_style(bgcolor=ft.Colors.PRIMARY, color=ft.Colors.ON_PRIMARY)
        ),
        progress_indicator_theme=ft.ProgressIndicatorTheme(
            color=ft.Colors.PRIMARY,
            linear_track_color=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            linear_min_height=7,
            border_radius=ft.BorderRadius.all(8),
        ),
        data_table_theme=ft.DataTableTheme(
            heading_row_color=colors.surface_container,
            heading_text_style=ft.TextStyle(
                color=ink, font_family=DISPLAY, weight=ft.FontWeight.W_700
            ),
            divider_thickness=1,
        ),
        dialog_theme=ft.DialogTheme(
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            shape=ft.RoundedRectangleBorder(radius=20),
        ),
    )


def button_style(**options: Any) -> ft.ButtonStyle:
    """Use the reference's rounded shape and a visible native keyboard focus ring."""
    return ft.ButtonStyle(
        shape=ft.RoundedRectangleBorder(radius=12),
        padding=ft.Padding.symmetric(horizontal=16, vertical=14),
        animation_duration=QUICK_MOTION_MS,
        text_style=ft.TextStyle(font_family=DISPLAY, weight=ft.FontWeight.W_700, size=13),
        side={ft.ControlState.FOCUSED: ft.BorderSide(2, ft.Colors.SECONDARY)},
        **options,
    )


def brand(part: str, *, light_ink: bool = False, size: int = 30) -> ft.Image:
    """Render the supplied crest or wordmark using a bundled vector asset."""
    variant = "white" if light_ink else "navy"
    return ft.Image(
        f"brand/{part}-{variant}.svg",
        height=size,
        fit=ft.BoxFit.CONTAIN,
        semantics_label="StudyForge" if part == "wordmark" else None,
        exclude_from_semantics=part == "crest",
    )


def heading(label: str) -> ft.Text:
    """Return a consistently styled screen title."""
    return ft.Text(label, theme_style=ft.TextThemeStyle.HEADLINE_SMALL, color=ft.Colors.ON_SURFACE)


def section_title(label: str, icon: ft.IconData | None = None) -> ft.Control:
    """Give related task and data panels a readable visual anchor."""
    title = ft.Text(label, theme_style=ft.TextThemeStyle.TITLE_MEDIUM)
    if icon is None:
        return title
    return ft.Row(
        [
            ft.Icon(icon, color=ft.Colors.SECONDARY, size=19),
            ft.Container(title, expand=True),
        ],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def risk_badge(level: LearningRisk) -> ft.Container:
    """Pair the risk color with the complete classification label."""
    background, ink, _ = RISK_COLORS[level]
    return ft.Container(
        ft.Text(level.value, color=ink, size=12, weight=ft.FontWeight.W_700),
        bgcolor=background,
        border_radius=20,
        padding=ft.Padding.symmetric(horizontal=11, vertical=5),
    )


def risk_panel(level: LearningRisk, *controls: ft.Control) -> ft.Container:
    """Draw the prototype's risk rail along a standard card."""
    card = panel(*controls)
    border = ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)
    card.border = ft.Border(
        left=ft.BorderSide(5, RISK_COLORS[level][2]), top=border, bottom=border, right=border
    )
    return card


def muted(label: str) -> ft.Text:
    """Return secondary text using the active theme."""
    return ft.Text(label, color=ft.Colors.ON_SURFACE_VARIANT)


def page_header(label: str, description: str, *commands: ft.Control) -> ft.ResponsiveRow:
    """Place a page action at the side or below the title according to available space."""
    return ft.ResponsiveRow(
        [
            ft.Column(
                [heading(label), muted(description)],
                spacing=4,
                col={"xs": 12, "md": 9} if commands else 12,
            ),
            *(
                [
                    ft.Row(
                        list(commands),
                        alignment=ft.MainAxisAlignment.END,
                        wrap=True,
                        col={"xs": 12, "md": 3},
                    )
                ]
                if commands
                else []
            ),
        ],
        spacing=GAP,
        run_spacing=4,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def feedback(message: str | None = None) -> ft.Text:
    """Return an error line that occupies space only when needed."""
    return ft.Text(message or "", color=ft.Colors.ERROR, visible=bool(message), selectable=True)


def panel(
    *controls: ft.Control, col: int | dict | None = None, highlight: bool = False
) -> ft.Container:
    """Place related controls on a restrained surface."""
    return ft.Container(
        content=ft.Column(
            list(controls), spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH
        ),
        bgcolor=ft.Colors.PRIMARY_CONTAINER if highlight else ft.Colors.SURFACE_CONTAINER_LOW,
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        border_radius=RADIUS,
        padding=PADDING,
        col=col,
    )


def button(
    label: str,
    command: Callable[[], None],
    *,
    icon: ft.IconData | None = None,
    primary: bool = False,
    destructive: bool = False,
) -> ft.Button | ft.TextButton:
    """Bind a labeled action with primary or destructive emphasis."""
    if primary:
        return ft.Button(
            label,
            icon=icon,
            on_click=lambda _: command(),
            style=button_style(
                bgcolor={
                    ft.ControlState.DEFAULT: ft.Colors.ERROR if destructive else ft.Colors.PRIMARY,
                    ft.ControlState.DISABLED: ft.Colors.SURFACE_CONTAINER_HIGHEST,
                },
                color={
                    ft.ControlState.DEFAULT: ft.Colors.ON_ERROR
                    if destructive
                    else ft.Colors.ON_PRIMARY,
                    ft.ControlState.DISABLED: ft.Colors.ON_SURFACE_VARIANT,
                },
            ),
        )
    return ft.TextButton(
        label,
        icon=icon,
        on_click=lambda _: command(),
        style=button_style(color=ft.Colors.ERROR if destructive else ft.Colors.ON_SURFACE),
    )


def actions(*controls: ft.Control) -> ft.Row:
    """Wrap actions when horizontal space is limited."""
    return ft.Row(list(controls), wrap=True, spacing=4, run_spacing=4)


def dropdown(
    label: str,
    options: Iterable[tuple[str, str]],
    *,
    value: str | None = None,
) -> ft.Dropdown:
    """Return a dropdown sized to its parent and populated with authorized choices."""
    return ft.Dropdown(
        label=label,
        value=value,
        expanded_insets=ft.Padding.all(0),
        border_color=ft.Colors.OUTLINE,
        focused_border_color=ft.Colors.SECONDARY,
        border_radius=RADIUS,
        filled=True,
        fill_color=ft.Colors.SURFACE_CONTAINER_LOWEST,
        options=[ft.DropdownOption(key, text) for key, text in options],
    )


def text_field(**options: Any) -> ft.TextField:
    """Use the same contrast and focus treatment for text inputs in both themes."""
    return ft.TextField(
        border_color=ft.Colors.OUTLINE,
        focused_border_color=ft.Colors.SECONDARY,
        border_radius=RADIUS,
        filled=True,
        fill_color=ft.Colors.SURFACE_CONTAINER_LOWEST,
        **options,
    )


def date_field(
    ctx: ScreenContext,
    label: str,
    value: date | None = None,
) -> tuple[ft.TextField, ft.Row]:
    """Collect an ISO date from typing or the native calendar."""
    field = text_field(label=label, value=value.isoformat() if value else "", expand=True)

    def open_calendar(_: ft.ControlEvent) -> None:
        try:
            current = parse_optional_date(field.value)
        except ValueError:
            current = None

        def pick(event: ft.ControlEvent) -> None:
            selected = event.control.value
            if selected is not None:
                field.value = (
                    selected.date() if isinstance(selected, datetime) else selected
                ).isoformat()
                if field.on_change is not None:
                    field.on_change(event)
                ctx.page.update()

        ctx.page.show_dialog(
            ft.DatePicker(value=datetime.combine(current or date.today(), time.min), on_change=pick)
        )

    return field, ft.Row(
        [
            field,
            ft.IconButton(
                ft.Icons.CALENDAR_MONTH_OUTLINED,
                tooltip="Choose date",
                on_click=lambda event: ctx.run(lambda: open_calendar(event)),
            ),
        ],
        vertical_alignment=ft.CrossAxisAlignment.START,
    )


def parse_optional_date(value: str | None) -> date | None:
    """Decode an empty or ISO calendar date field."""
    text = (value or "").strip()
    if not text:
        return None
    try:
        day = date.fromisoformat(text)
        if text == day.isoformat():
            return day
    except ValueError:
        pass
    raise ValueError("Enter the date as YYYY-MM-DD or choose it from the calendar.")


def required_date(value: str | None) -> date:
    """Decode a required date field."""
    day = parse_optional_date(value)
    if day is None:
        raise ValueError("Choose a date.")
    return day


def whole_number(value: str | None, label: str) -> int:
    """Decode a whole-number input with readable feedback."""
    try:
        return int((value or "").strip())
    except ValueError:
        raise ValueError(f"Enter a whole number for {label}.") from None


def percent(value: float | None) -> str:
    """Display a measured percentage or the explicit unassessed state."""
    return "Unassessed" if value is None else f"{value:.1f}%"


def prediction_detail(prediction: RiskPrediction) -> str:
    """Render the source and evidence available for the current estimate."""
    if prediction.probabilities is None:
        return f"{prediction.source.value} · {prediction.observations} of 3 recent scores"
    return (
        f"{prediction.source.value} v{prediction.model_version} · "
        f"{prediction.observations} recent scores"
    )


def prediction_evidence(prediction: RiskPrediction) -> ft.Column:
    """Show provenance and the model's class estimates when available."""
    evidence = [muted(prediction_detail(prediction))]
    if prediction.probabilities is not None:
        evidence.append(
            muted(
                "Model probabilities · "
                + " · ".join(
                    f"{level.value} {value:.1%}"
                    for level, value in zip(LearningRisk, prediction.probabilities, strict=True)
                )
            )
        )
    return ft.Column(evidence, spacing=4)


def mastery_meter(value: float | None) -> ft.Column:
    """Display the measured value next to its meter, including unassessed topics."""
    controls: list[ft.Control] = [muted(f"Mastery · {percent(value)}")]
    if value is not None:
        controls.append(ft.ProgressBar(value=value / 100))
    return ft.Column(controls, spacing=5, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def show_form(
    ctx: ScreenContext,
    title: str,
    controls: list[ft.Control],
    submit: Callable[[], str | None],
    *,
    submit_label: str = "Save",
    destructive: bool = False,
    secrets: tuple[ft.TextField, ...] = (),
) -> None:
    """Open a modal form that retains ordinary inputs when a command fails."""
    error_view = feedback()

    def clear_secrets() -> None:
        for secret in secrets:
            secret.value = ""

    def save() -> None:
        try:
            error = submit()
        except (ApplicationError, ValueError) as exc:
            error = str(exc)
        finally:
            clear_secrets()
        if error is None:
            ctx.page.pop_dialog()
        else:
            error_view.value = error
            error_view.visible = True
        ctx.page.update()

    def dismiss() -> None:
        clear_secrets()
        ctx.page.pop_dialog()

    ctx.page.show_dialog(
        ft.AlertDialog(
            modal=True,
            scrollable=True,
            title=ft.Text(title, theme_style=ft.TextThemeStyle.TITLE_LARGE),
            inset_padding=ft.Padding.symmetric(horizontal=16, vertical=20),
            content=ft.Container(ft.Column([*controls, error_view], tight=True), width=420),
            actions=[
                button("Cancel", dismiss),
                button(submit_label, lambda: ctx.run(save), primary=True, destructive=destructive),
            ],
            on_dismiss=lambda _: clear_secrets(),
        )
    )


def confirm_delete(ctx: ScreenContext, label: str, submit: Callable[[], str | None]) -> None:
    """Ask for confirmation before an undoable deletion."""
    show_form(
        ctx,
        f"Delete {label}?",
        [muted("The record is removed from active views. Use Undo to restore it.")],
        submit,
        submit_label="Delete",
        destructive=True,
    )


def secret_field(label: str, *, icon: ft.IconData | None = None) -> ft.TextField:
    """Collect a secret while keeping masking and autocomplete settings consistent."""
    return text_field(
        label=label,
        password=True,
        prefix_icon=icon,
        can_reveal_password=True,
        autocorrect=False,
        enable_suggestions=False,
    )
