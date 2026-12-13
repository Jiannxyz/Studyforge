"""Render the dashboard from one confirmed academic snapshot."""

from datetime import date, timedelta
from math import pi, tau

import flet as ft
from flet import canvas as cv

from ml.contracts import LearningRisk
from services.academic_contracts import DashboardSummary, RankedTopic
from viewmodels.dashboard import DashboardRiskRow, DashboardViewModel
from views.ui import (
    DISPLAY,
    GAP,
    ScreenContext,
    actions,
    button,
    button_style,
    feedback,
    mastery_meter,
    muted,
    page_header,
    panel,
    percent,
    prediction_evidence,
    risk_badge,
    risk_panel,
    section_title,
)

SECTION_GAP = 20
HALF_WIDTH = {"xs": 12, "lg": 6}
ASSESSMENT_COLORS = ("#93324F", "#FFDFE8")


def _icon_tile(icon: ft.IconData, colors: tuple[str, str], *, size: int = 36) -> ft.Container:
    """Give dashboard labels a consistent, color-coded leading icon."""
    ink, fill = colors
    return ft.Container(
        ft.Icon(icon, color=ink, size=18),
        width=size,
        height=size,
        alignment=ft.Alignment.CENTER,
        gradient=ft.LinearGradient(
            begin=ft.Alignment.TOP_LEFT,
            end=ft.Alignment.BOTTOM_RIGHT,
            colors=[fill, ft.Colors.with_opacity(0.90, fill)],
        ),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.55, ft.Colors.WHITE)),
        border_radius=11,
    )


def _dashboard_title(label: str, icon: ft.IconData, colors: tuple[str, str]) -> ft.Row:
    return ft.Row(
        [
            _icon_tile(icon, colors, size=32),
            ft.Container(section_title(label), expand=True),
        ],
        spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def _learning_progress(summary: DashboardSummary) -> ft.Container:
    mastery = summary.average_mastery_percent
    shapes = [
        cv.Circle(
            54,
            54,
            48,
            paint=ft.Paint(
                color=ft.Colors.OUTLINE_VARIANT, style=ft.PaintingStyle.STROKE, stroke_width=9
            ),
        ),
    ]
    if mastery is not None and mastery > 0:
        shapes.append(
            cv.Arc(
                6,
                6,
                96,
                96,
                start_angle=-pi / 2,
                sweep_angle=tau * mastery / 100,
                paint=ft.Paint(
                    color=ft.Colors.SECONDARY,
                    style=ft.PaintingStyle.STROKE,
                    stroke_width=9,
                    stroke_cap=ft.StrokeCap.ROUND,
                ),
            )
        )
    meter = cv.Canvas(
        shapes,
        content=ft.Container(
            ft.Column(
                [
                    ft.Text(
                        percent(mastery),
                        font_family=DISPLAY,
                        size=25 if mastery is not None else 14,
                        weight=ft.FontWeight.W_900,
                        color=ft.Colors.ON_SURFACE,
                    ),
                    ft.Text("Mastery", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=3,
                tight=True,
            ),
            alignment=ft.Alignment.CENTER,
        ),
        width=108,
        height=108,
    )
    return panel(
        _dashboard_title("Learning progress", ft.Icons.INSIGHTS_ROUNDED, ("#17677B", "#C6EDF5")),
        ft.Row(
            [
                meter,
                ft.Column(
                    [
                        ft.Text(
                            f"{summary.assessed_topic_count} of "
                            f"{summary.topic_count} topics assessed",
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.ProgressBar(
                            value=summary.assessed_topic_count / max(1, summary.topic_count),
                            color=ft.Colors.SECONDARY,
                        ),
                        muted(f"Completed study sessions · {summary.completed_session_count}"),
                    ],
                    expand=True,
                    spacing=8,
                ),
            ],
            spacing=GAP,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        col=HALF_WIDTH,
    )


def _study_focus(ctx: ScreenContext, first: RankedTopic | None) -> ft.Container:
    title = "Your next study priority" if first else "Build your study plan"
    detail = (
        f"Start with {first.topic_title} in {first.course_name}."
        if first
        else "Add a course and topic, then record an assessment to see your progress."
    )
    route, label = ("planner", "Open study planner") if first else ("courses", "Open Courses")
    focus = ft.Column(
        [
            ft.Text(
                title, size=20, font_family=DISPLAY, weight=ft.FontWeight.W_700, color="#FFFFFF"
            ),
            ft.Text(detail, color="#D9F2EE"),
            *(
                [
                    ft.Button(
                        label,
                        icon=ft.Icons.ARROW_FORWARD,
                        style=button_style(bgcolor="#E7F6F4", color="#154A47"),
                        on_click=lambda _: ctx.run(lambda: ctx.go(route)),
                    )
                ]
                if ctx.permits("session:read" if first else "course:read")
                else []
            ),
        ],
        spacing=12,
        col={"xs": 12, "sm": 8},
    )
    card = panel(
        ft.ResponsiveRow(
            [
                focus,
                ft.Image(
                    "dashboard/study-planner.png",
                    col={"xs": 12, "sm": 4},
                    height=128,
                    fit=ft.BoxFit.CONTAIN,
                    exclude_from_semantics=True,
                ),
            ],
            breakpoints={"xs": 0, "sm": 520},
            spacing=12,
            run_spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
    card.gradient = ft.LinearGradient(
        begin=ft.Alignment.TOP_LEFT,
        end=ft.Alignment.BOTTOM_RIGHT,
        colors=[
            ft.Colors.with_opacity(0.96, "#12465D"),
            ft.Colors.with_opacity(0.92, "#096A69"),
            ft.Colors.with_opacity(0.94, "#31597D"),
        ],
    )
    return card


def _assessment_card(
    ctx: ScreenContext, assessments: tuple[RankedTopic, ...], today: date
) -> ft.Container:
    deadlines = [
        ft.Row(
            [
                _icon_tile(ft.Icons.EVENT_OUTLINED, ASSESSMENT_COLORS),
                ft.Column(
                    [
                        ft.Text(row.topic_title, weight=ft.FontWeight.W_600),
                        muted(
                            (today + timedelta(days=row.days_until_assessment or 0)).strftime(
                                "%d %b %Y"
                            )
                        ),
                    ],
                    expand=True,
                    spacing=3,
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
        )
        for row in assessments
    ]
    return panel(
        _dashboard_title("Upcoming assessments", ft.Icons.EVENT_OUTLINED, ASSESSMENT_COLORS),
        *(deadlines or [muted("No upcoming assessment deadlines.")]),
        *(
            [
                actions(
                    button(
                        "Open assessments",
                        lambda: ctx.run(lambda: ctx.go("assessments")),
                        icon=ft.Icons.ARROW_FORWARD,
                    )
                )
            ]
            if ctx.permits("assessment:read")
            else []
        ),
        col=HALF_WIDTH,
    )


def _metric_card(
    label: str, value: int | str, icon: ft.IconData, colors: tuple[str, str]
) -> ft.Container:
    """Align the icon, value, and label on a softly tinted glass surface."""
    card = panel(
        ft.ResponsiveRow(
            [
                ft.Container(
                    _icon_tile(icon, colors),
                    alignment=ft.Alignment.CENTER_LEFT,
                    col={"xs": 12, "sm": 3},
                ),
                ft.Column(
                    [
                        ft.Text(label, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                        ft.Text(
                            str(value), size=20, font_family=DISPLAY, weight=ft.FontWeight.W_700
                        ),
                    ],
                    spacing=4,
                    col={"xs": 12, "sm": 9},
                ),
            ],
            breakpoints={"xs": 0, "sm": 520},
            spacing=8,
            run_spacing=6,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        col={"xs": 6},
    )
    card.padding = ft.Padding.symmetric(horizontal=12, vertical=12)
    card.alignment = ft.Alignment.CENTER_LEFT
    card.height = 112
    card.gradient = ft.LinearGradient(
        begin=ft.Alignment.TOP_LEFT,
        end=ft.Alignment.BOTTOM_RIGHT,
        colors=[
            ft.Colors.with_opacity(0.30, colors[1]),
            ft.Colors.with_opacity(0.74, ft.Colors.SURFACE_CONTAINER_LOWEST),
        ],
    )
    return card


def _risk_summary(rows: tuple[DashboardRiskRow, ...]) -> ft.Container:
    """Give the computed distribution a full-width table with evenly spaced rows."""
    table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("Risk level")),
            ft.DataColumn(ft.Text("Topics"), numeric=True),
            ft.DataColumn(ft.Text("Share"), numeric=True),
        ],
        rows=[
            ft.DataRow(
                cells=[
                    ft.DataCell(ft.Text(row.label)),
                    ft.DataCell(ft.Text(str(row.count))),
                    ft.DataCell(
                        ft.Text("—" if row.share_percent is None else f"{row.share_percent:.1f}%")
                    ),
                ]
            )
            for row in rows
        ],
        column_spacing=20,
        horizontal_margin=12,
        heading_row_height=44,
        data_row_min_height=48,
    )
    return panel(
        _dashboard_title("Topic risk summary", ft.Icons.QUERY_STATS, ("#47528A", "#E0E5FF")),
        table,
        muted("Share of all active topics. Unassessed topics have no recorded score."),
        col=HALF_WIDTH,
    )


def _model_card(rankings: tuple[RankedTopic, ...]) -> ft.Container:
    """Explain the trained model and fallback using the current estimate metadata."""
    model = next(
        (
            row.prediction
            for row in rankings
            if row.prediction is not None and row.prediction.evaluation is not None
        ),
        None,
    )
    details = [
        muted(
            "A topic needs three recorded scores for a trained estimate. StudyForge uses "
            "its study rules when history is too short or the model is unavailable."
        )
    ]
    if model is not None and (benchmark := model.evaluation) is not None:
        details = [
            ft.Text(
                f"{benchmark.accuracy:.2%} accuracy · Macro F1 {benchmark.macro_f1:.3f}",
                weight=ft.FontWeight.W_600,
            ),
            muted(
                f"OULAD benchmark across {benchmark.windows:,} held-out windows. "
                "The benchmark uses module-level scores. Local topic accuracy is unvalidated."
            ),
        ]
    return panel(
        _dashboard_title(
            f"Learning risk model v{model.model_version}"
            if model is not None
            else "Learning risk model",
            ft.Icons.ANALYTICS_OUTLINED,
            ("#743F81", "#F3DEF5"),
        ),
        *details,
        actions(
            ft.TextButton(
                "Read the model card",
                icon=ft.Icons.OPEN_IN_NEW,
                url="https://github.com/Jiannxyz/Studyforge/blob/main/docs/ml/model-card.md",
            )
        ),
    )


def build_dashboard_view(ctx: ScreenContext, vm: DashboardViewModel) -> ft.Column:
    """Show current statistics, ranked recommendations, deadlines and model evidence."""
    body = ft.Column(spacing=SECTION_GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    active_filter = "All"

    def render() -> None:
        data = vm.dashboard
        error = feedback(vm.error)
        if data is None:
            body.controls = [error] if vm.error else [ft.ProgressBar()]
            return
        summary = data.summary
        upcoming = vm.upcoming_assessments
        metrics = (
            ("Courses", summary.course_count),
            ("Topics", summary.topic_count),
            ("Assessed topics", summary.assessed_topic_count),
            ("Planned sessions", summary.planned_session_count),
            ("In progress", summary.in_progress_session_count),
            ("Completed sessions", summary.completed_session_count),
            ("Missed sessions", summary.missed_session_count),
            ("Overdue sessions", summary.overdue_session_count),
            ("Daily budget", f"{data.daily_budget_minutes} min"),
            ("Reserved", f"{data.reserved_minutes} min"),
            ("Available", f"{data.available_minutes} min"),
        )
        metrics_panel = ft.ResponsiveRow(
            [
                _metric_card(label, value, icon, colors)
                for label, value, icon, colors in (
                    (
                        "Active courses",
                        summary.course_count,
                        ft.Icons.BOOK_OUTLINED,
                        ("#146453", "#CBF0E4"),
                    ),
                    (
                        "Assessed topics",
                        summary.assessed_topic_count,
                        ft.Icons.FACT_CHECK_OUTLINED,
                        ("#5D3A94", "#E9DBFF"),
                    ),
                    (
                        "Completed study",
                        f"{summary.completed_study_minutes} min",
                        ft.Icons.HISTORY_ROUNDED,
                        ("#864915", "#FFE3BB"),
                    ),
                    (
                        "Available today",
                        f"{data.available_minutes} min",
                        ft.Icons.TIMER_OUTLINED,
                        ("#275A94", "#D5E7FF"),
                    ),
                )
            ],
            spacing=GAP,
            run_spacing=GAP,
        )
        recommendations = [
            risk_panel(
                row.risk_level,
                section_title(f"{row.rank}. {row.topic_title}"),
                actions(risk_badge(row.risk_level)),
                muted(f"{row.course_name} · {row.priority_percent:.1f}% priority"),
                mastery_meter(row.mastery_percent, row.mastery_state),
                ft.Text(row.explanation),
                *([prediction_evidence(row.prediction)] if row.prediction else []),
            )
            for row in vm.ranked_topics
            if active_filter == "All"
            or active_filter
            == ("Unassessed" if row.mastery_percent is None else row.risk_level.value)
        ]
        body.controls = [
            error,
            ft.ResponsiveRow(
                [_assessment_card(ctx, upcoming, data.as_of_date), _learning_progress(summary)],
                spacing=SECTION_GAP,
                run_spacing=SECTION_GAP,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                scroll=ft.ScrollMode.HIDDEN,
            ),
            ft.ResponsiveRow(
                [
                    _risk_summary(vm.risk_summary),
                    ft.Column(
                        [
                            metrics_panel,
                            _study_focus(ctx, next(iter(vm.ranked_topics), None)),
                        ],
                        col=HALF_WIDTH,
                        spacing=GAP,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                ],
                spacing=SECTION_GAP,
                run_spacing=SECTION_GAP,
            ),
            ft.ResponsiveRow(
                [
                    ft.Column(
                        [
                            _dashboard_title(
                                "Adaptive priority queue",
                                ft.Icons.LOW_PRIORITY,
                                ("#526722", "#ECF2CF"),
                            ),
                            actions(
                                *[
                                    ft.Chip(
                                        label=ft.Text(label),
                                        selected=active_filter == label,
                                        selected_color=ft.Colors.SECONDARY_CONTAINER,
                                        on_select=lambda _, value=label: ctx.run(
                                            lambda: select_filter(value)
                                        ),
                                    )
                                    for label in (
                                        "All",
                                        *(level.value for level in LearningRisk),
                                        "Unassessed",
                                    )
                                ],
                            ),
                            *(
                                recommendations
                                or [
                                    panel(
                                        muted(
                                            "No recommendations match this filter."
                                            if vm.ranked_topics
                                            else "Add topics to see recommendations."
                                        )
                                    )
                                ]
                            ),
                        ],
                        col={"xs": 12, "lg": 7},
                        spacing=GAP,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                    ft.Column(
                        [
                            _model_card(vm.ranked_topics),
                            panel(
                                section_title("Study overview"),
                                *[
                                    ft.Row(
                                        [ft.Text(label, expand=True), ft.Text(str(value))],
                                        vertical_alignment=ft.CrossAxisAlignment.START,
                                    )
                                    for label, value in metrics
                                ],
                            ),
                        ],
                        col={"xs": 12, "lg": 5},
                        spacing=SECTION_GAP,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                ],
                spacing=SECTION_GAP,
                run_spacing=SECTION_GAP,
            ),
        ]

    def select_filter(value: str) -> None:
        nonlocal active_filter
        active_filter = value
        render()

    def refresh() -> None:
        vm.refresh()
        render()

    refresh()
    ctx.watch(render)
    return ft.Column(
        [
            page_header(
                "Dashboard",
                "Mastery, learning risk and your upcoming study commitments.",
                button("Refresh", lambda: ctx.run(refresh), icon=ft.Icons.REFRESH),
            ),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
