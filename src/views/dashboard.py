"""Render the dashboard from one confirmed academic snapshot."""

from datetime import timedelta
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

SECTION_GAP = 24


def _focus(
    ctx: ScreenContext,
    summary: DashboardSummary,
    first: RankedTopic | None,
    next_assessment: RankedTopic | None,
) -> ft.Container:
    mastery = summary.average_mastery_percent
    shapes = [
        cv.Circle(
            64,
            64,
            58,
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
                116,
                116,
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
                    muted("Mastery"),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=3,
                tight=True,
            ),
            alignment=ft.Alignment.CENTER,
        ),
        width=128,
        height=128,
    )
    title = "Your next study priority" if first else "Build your study plan"
    detail = (
        f"Start with {first.topic_title} in {first.course_name}."
        if first
        else "Add a course and topic, then record an assessment to see your progress."
    )
    if next_assessment is not None:
        days = next_assessment.days_until_assessment
        title = "Assessment due today" if days == 0 else f"Next assessment in {days} days"
        if days == 1:
            title = "Next assessment tomorrow"
    route, label = ("planner", "Open study planner") if first else ("courses", "Open Courses")
    focus = ft.Column(
        [
            ft.Text(title, theme_style=ft.TextThemeStyle.TITLE_LARGE),
            *(
                [muted(f"Upcoming · {next_assessment.topic_title}")]
                if next_assessment is not None
                else []
            ),
            ft.Text(detail),
            *(
                [
                    button(
                        label,
                        lambda: ctx.run(lambda: ctx.go(route)),
                        icon=ft.Icons.ARROW_FORWARD,
                        primary=True,
                    )
                ]
                if ctx.permits("session:read" if first else "course:read")
                else []
            ),
        ],
        spacing=12,
        col={"xs": 12, "sm": 8},
    )
    return panel(
        ft.ResponsiveRow(
            [
                focus,
                ft.Container(meter, alignment=ft.Alignment.CENTER, col={"xs": 12, "sm": 4}),
            ],
            spacing=GAP,
            run_spacing=GAP,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        highlight=True,
    )


def _metric_card(label: str, value: int | str, icon: ft.IconData) -> ft.Container:
    """Align the icon, value, and label across the four dashboard metrics."""
    card = panel(
        ft.Column(
            [
                ft.Icon(icon, color=ft.Colors.PRIMARY, size=20),
                ft.Text(str(value), size=20, font_family=DISPLAY, weight=ft.FontWeight.W_700),
                muted(label),
            ],
            spacing=6,
        ),
        col={"xs": 6, "md": 3},
    )
    card.padding = ft.Padding.symmetric(horizontal=16, vertical=14)
    card.height = 128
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
        section_title("Topic risk summary", ft.Icons.QUERY_STATS),
        table,
        muted("Share of all active topics. Unassessed topics have no recorded score."),
        col={"xs": 12, "md": 6},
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
        section_title(
            f"Learning risk model v{model.model_version}"
            if model is not None
            else "Learning risk model",
            ft.Icons.ANALYTICS_OUTLINED,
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
                _metric_card(label, value, icon)
                for label, value, icon in (
                    ("Active courses", summary.course_count, ft.Icons.BOOK_OUTLINED),
                    ("Assessed topics", summary.assessed_topic_count, ft.Icons.FACT_CHECK_OUTLINED),
                    (
                        "Completed study",
                        f"{summary.completed_study_minutes} min",
                        ft.Icons.HISTORY_ROUNDED,
                    ),
                    ("Available today", f"{data.available_minutes} min", ft.Icons.TIMER_OUTLINED),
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
        deadlines = [
            ft.Column(
                [
                    ft.Text(row.topic_title, weight=ft.FontWeight.W_600),
                    muted(
                        (data.as_of_date + timedelta(days=row.days_until_assessment or 0)).strftime(
                            "%d %b %Y"
                        )
                    ),
                ],
                spacing=4,
            )
            for row in upcoming
        ]
        body.controls = [
            error,
            _focus(
                ctx,
                summary,
                next(iter(vm.ranked_topics), None),
                next(iter(upcoming), None),
            ),
            metrics_panel,
            ft.ResponsiveRow(
                [
                    _risk_summary(vm.risk_summary),
                    ft.Column(
                        [
                            panel(
                                section_title("Upcoming assessments", ft.Icons.EVENT_OUTLINED),
                                *(deadlines or [muted("No upcoming assessment deadlines.")]),
                            ),
                            _model_card(vm.ranked_topics),
                        ],
                        col={"xs": 12, "md": 6},
                        spacing=SECTION_GAP,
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
                            section_title("Adaptive priority queue", ft.Icons.LOW_PRIORITY),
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
                        col={"xs": 12, "md": 7},
                        spacing=GAP,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                    panel(
                        section_title("Study overview"),
                        *[
                            ft.Row(
                                [ft.Text(label, expand=True), ft.Text(str(value))],
                                vertical_alignment=ft.CrossAxisAlignment.START,
                            )
                            for label, value in metrics
                        ],
                        col={"xs": 12, "md": 5},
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
