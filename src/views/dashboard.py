"""Render the dashboard from one confirmed academic snapshot."""

from datetime import timedelta

import flet as ft

from viewmodels.dashboard import DashboardViewModel
from views.ui import (
    GAP,
    ScreenContext,
    actions,
    button,
    feedback,
    heading,
    muted,
    panel,
    percent,
    prediction_detail,
)


def build_dashboard_view(ctx: ScreenContext, vm: DashboardViewModel) -> ft.Column:
    """Show current statistics and recommendations, including refresh failures."""
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def render() -> None:
        data = vm.dashboard
        controls = [feedback(vm.error)]
        if data is None:
            if not vm.error:
                controls.append(muted("Loading academic progress…"))
            body.controls = controls
            return

        summary = data.summary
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
        if vm.is_empty:
            controls.append(
                panel(
                    ft.Text("Start with a course"),
                    muted(
                        "Add a course and topic, then record an assessment to see progress here."
                    ),
                    actions(button("Open Courses", lambda: ctx.run(lambda: ctx.go("courses")))),
                )
            )

        mastery = summary.average_mastery_percent
        mastery_items = [muted("Average mastery"), heading(percent(mastery))]
        if mastery is not None:
            mastery_items.append(ft.ProgressBar(value=mastery / 100))

        table = ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Measure")),
                ft.DataColumn(ft.Text("Total"), numeric=True),
            ],
            rows=[
                ft.DataRow(cells=[ft.DataCell(ft.Text(label)), ft.DataCell(ft.Text(str(value)))])
                for label, value in metrics
            ],
            heading_row_height=36,
            data_row_min_height=34,
            data_row_max_height=48,
            horizontal_margin=10,
            column_spacing=18,
        )
        recommendations = [
            ft.Column(
                [
                    ft.Text(f"{row.rank}. {row.topic_title}", weight=ft.FontWeight.W_600),
                    muted(
                        f"{row.course_name} · {row.risk_level.value} · "
                        f"{row.priority_percent:.1f}% priority"
                    ),
                    muted(row.explanation),
                    *([muted(prediction_detail(row.prediction))] if row.prediction else []),
                ],
                spacing=4,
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
                    ft.Text(f"Risk model v{model.model_version}", weight=ft.FontWeight.W_600),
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
        deadlines = []
        for assessment in vm.upcoming_assessments:
            deadline = data.as_of_date + timedelta(days=assessment.days_until_assessment or 0)
            deadlines.append(ft.Text(f"{assessment.topic_title} · {deadline:%d %b %Y}"))
        controls.extend(
            [
                ft.ResponsiveRow(
                    [
                        panel(*mastery_items, col={"xs": 12, "sm": 6}),
                        panel(
                            muted("Completed study"),
                            heading(f"{summary.completed_study_minutes} min"),
                            col={"xs": 12, "sm": 6},
                        ),
                    ],
                    spacing=GAP,
                    run_spacing=GAP,
                ),
                ft.ResponsiveRow(
                    [
                        ft.Column(
                            [
                                panel(
                                    ft.Text(
                                        "Ranked recommendations",
                                        theme_style=ft.TextThemeStyle.TITLE_MEDIUM,
                                    ),
                                    *(
                                        recommendations
                                        or [muted("Add topics to see recommendations.")]
                                    ),
                                ),
                                panel(
                                    ft.Text(
                                        "Upcoming assessments",
                                        theme_style=ft.TextThemeStyle.TITLE_MEDIUM,
                                    ),
                                    *(deadlines or [muted("No upcoming assessment deadlines.")]),
                                ),
                            ],
                            col={"xs": 12, "md": 7},
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        ),
                        panel(
                            ft.Text("Study overview", theme_style=ft.TextThemeStyle.TITLE_MEDIUM),
                            ft.Row([table], scroll=ft.ScrollMode.AUTO),
                            col={"xs": 12, "md": 5},
                        ),
                    ],
                    spacing=GAP,
                    run_spacing=GAP,
                ),
                *model_notes,
            ]
        )
        body.controls = controls

    def refresh() -> None:
        vm.refresh()
        render()

    refresh()
    ctx.watch(render)
    return ft.Column(
        [
            heading("Dashboard"),
            actions(button("Refresh", lambda: ctx.run(refresh), icon=ft.Icons.REFRESH)),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
