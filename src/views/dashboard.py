"""Render the dashboard from one confirmed academic snapshot."""

from datetime import timedelta
from math import pi, tau

import flet as ft
from flet import canvas as cv

from services.academic_contracts import DashboardSummary, RankedTopic
from viewmodels.dashboard import DashboardViewModel
from views.ui import (
    DISPLAY,
    EDITORIAL,
    EMBER,
    GAP,
    HERO_TEXT,
    HERO_TILE,
    INK,
    NAVY,
    ScreenContext,
    actions,
    button,
    button_style,
    feedback,
    heading,
    mastery_meter,
    muted,
    panel,
    percent,
    prediction_evidence,
    risk_badge,
    risk_panel,
    section_title,
)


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
            paint=ft.Paint(color=HERO_TILE, style=ft.PaintingStyle.STROKE, stroke_width=9),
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
                    color=EMBER,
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
                        color=INK,
                    ),
                    ft.Text("Mastery", size=12, color=HERO_TEXT),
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
            ft.Text(
                title,
                size=28,
                color=INK,
                font_family=DISPLAY,
                weight=ft.FontWeight.W_900,
            ),
            *(
                [ft.Text(f"Upcoming · {next_assessment.topic_title}", color=HERO_TEXT)]
                if next_assessment is not None
                else []
            ),
            ft.Text(detail, color=HERO_TEXT, font_family=EDITORIAL),
            *(
                [
                    ft.Button(
                        label,
                        icon=ft.Icons.ARROW_FORWARD,
                        bgcolor=EMBER,
                        color=NAVY,
                        style=button_style(),
                        on_click=lambda _: ctx.run(lambda: ctx.go(route)),
                    )
                ]
                if ctx.permits("session:read" if first else "course:read")
                else []
            ),
        ],
        spacing=12,
        col={"xs": 12, "md": 6},
    )
    chips = ft.Column(
        [
            ft.Container(
                ft.Row(
                    [
                        ft.Text(
                            str(value),
                            size=20,
                            color=INK,
                            font_family=DISPLAY,
                            weight=ft.FontWeight.W_800,
                        ),
                        ft.Text(label, color=HERO_TEXT, expand=True),
                    ],
                ),
                bgcolor=HERO_TILE,
                border_radius=12,
                padding=10,
            )
            for label, value in (
                ("High-risk topics", summary.high_risk_topic_count),
                ("Missed sessions", summary.missed_session_count),
                ("Topics on track", summary.on_track_topic_count),
            )
        ],
        spacing=8,
        col={"xs": 12, "md": 3},
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    return ft.Container(
        ft.ResponsiveRow(
            [
                ft.Container(meter, alignment=ft.Alignment.CENTER, col={"xs": 12, "md": 3}),
                focus,
                chips,
            ],
            spacing=20,
            run_spacing=20,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        gradient=ft.LinearGradient(
            begin=ft.Alignment.BOTTOM_LEFT,
            end=ft.Alignment.TOP_RIGHT,
            colors=[NAVY, NAVY, "#3D1D38"],
        ),
        border_radius=24,
        padding=22,
    )


def build_dashboard_view(ctx: ScreenContext, vm: DashboardViewModel) -> ft.Column:
    """Show current statistics, ranked recommendations, deadlines and model evidence."""
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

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
            ("Unassessed topics", summary.unassessed_topic_count),
            ("On Track", summary.on_track_topic_count),
            ("Moderate Risk", summary.moderate_risk_topic_count),
            ("High Risk", summary.high_risk_topic_count),
            ("Planned sessions", summary.planned_session_count),
            ("In progress", summary.in_progress_session_count),
            ("Completed sessions", summary.completed_session_count),
            ("Missed sessions", summary.missed_session_count),
            ("Overdue sessions", summary.overdue_session_count),
            ("Daily budget", f"{data.daily_budget_minutes} min"),
            ("Reserved", f"{data.reserved_minutes} min"),
            ("Available", f"{data.available_minutes} min"),
        )
        cards = ft.ResponsiveRow(
            [
                panel(
                    muted(label),
                    ft.Text(str(value), size=23, font_family=DISPLAY, weight=ft.FontWeight.W_900),
                    col={"xs": 6, "md": 3},
                )
                for label, value in (
                    ("Average mastery", percent(summary.average_mastery_percent)),
                    ("High-risk topics", summary.high_risk_topic_count),
                    ("Completed study", f"{summary.completed_study_minutes} min"),
                    ("Available today", f"{data.available_minutes} min"),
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
                mastery_meter(row.mastery_percent),
                ft.Text(row.explanation),
                *([prediction_evidence(row.prediction)] if row.prediction else []),
            )
            for row in vm.ranked_topics
        ]
        model = next(
            (
                row.prediction
                for row in vm.ranked_topics
                if row.prediction and row.prediction.evaluation
            ),
            None,
        )
        model_notes = []
        if model is not None and model.evaluation is not None:
            benchmark = model.evaluation
            model_notes.append(
                panel(
                    section_title(
                        f"Risk model v{model.model_version}", ft.Icons.ANALYTICS_OUTLINED
                    ),
                    muted(
                        f"OULAD held-out accuracy {benchmark.accuracy:.1%} · "
                        f"macro F1 {benchmark.macro_f1:.3f} · {benchmark.windows:,} windows."
                    ),
                    muted(
                        "Trained on module-level scores. StudyForge topic predictions remain "
                        "unvalidated on local learners."
                    ),
                )
            )
        deadlines = [
            ft.Text(
                f"{row.topic_title} · "
                f"{data.as_of_date + timedelta(days=row.days_until_assessment or 0):%d %b %Y}"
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
            cards,
            ft.ResponsiveRow(
                [
                    ft.Column(
                        [
                            section_title("Adaptive priority queue", ft.Icons.LOW_PRIORITY),
                            *(
                                recommendations
                                or [panel(muted("Add topics to see recommendations."))]
                            ),
                        ],
                        col={"xs": 12, "md": 7},
                        spacing=GAP,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                    ft.Column(
                        [
                            panel(
                                section_title("Upcoming assessments", ft.Icons.EVENT_OUTLINED),
                                *(deadlines or [muted("No upcoming assessment deadlines.")]),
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
                            ),
                            *model_notes,
                        ],
                        col={"xs": 12, "md": 5},
                        spacing=GAP,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                ],
                spacing=GAP,
                run_spacing=GAP,
            ),
        ]

    def refresh() -> None:
        vm.refresh()
        render()

    refresh()
    ctx.watch(render)
    return ft.Column(
        [
            heading("Dashboard"),
            muted("Mastery, learning risk and your upcoming study commitments."),
            actions(button("Refresh", lambda: ctx.run(refresh), icon=ft.Icons.REFRESH)),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
