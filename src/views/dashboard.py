"""Presentation of the StudyForge dashboard using the exported Stitch layout."""

from collections.abc import Callable
from datetime import timedelta

import flet as ft

from ml.contracts import LearningRisk, RiskSource
from services.academic_contracts import DashboardSummary, DashboardView, RankedTopic
from services.ai_port import AITask
from viewmodels.dashboard import DashboardRiskRow, DashboardViewModel
from views.ui import COMPACT_WIDTH, MONO, ScreenContext, feedback, is_dark, muted, percent

_GAP = 14
_RULE = ft.Colors.OUTLINE_VARIANT
_SURFACE = ft.Colors.SURFACE_CONTAINER_LOW
_INSET_SURFACE = ft.Colors.SURFACE_CONTAINER_LOWEST
_UNASSESSED = "Unassessed"
_RISK_SKINS = {
    LearningRisk.ON_TRACK.value: (
        ("#15803D", "#DCFCE7", "#14532D"),
        ("#34D399", "#0E2E22", "#6EE7B7"),
    ),
    LearningRisk.MODERATE.value: (
        ("#B45309", "#FEF3C7", "#78350F"),
        ("#FBBF24", "#2E220D", "#FCD34D"),
    ),
    LearningRisk.HIGH.value: (("#B91C1C", "#FEE2E2", "#7F1D1D"), ("#F87171", "#32181A", "#FCA5A5")),
    _UNASSESSED: (("#4B5563", "#E5E7EB", "#1F2937"), ("#94A3B8", "#1E252A", "#CBD5E1")),
}


def _small(label: str) -> ft.Text:
    return ft.Text(label, size=12, color=ft.Colors.ON_SURFACE_VARIANT)


def _mono(label: str) -> ft.Text:
    return ft.Text(label, size=11, font_family=MONO, color=ft.Colors.ON_SURFACE_VARIANT)


def _title(label: str, size: int = 14) -> ft.Text:
    return ft.Text(label, size=size, weight=ft.FontWeight.W_600, color=ft.Colors.ON_SURFACE)


def _button(
    label: str,
    command: Callable[[], None],
    *,
    icon: ft.IconData | None = None,
    primary: bool = False,
) -> ft.TextButton:
    return ft.TextButton(
        label,
        icon=icon,
        on_click=lambda _: command(),
        style=ft.ButtonStyle(
            bgcolor=ft.Colors.PRIMARY if primary else ft.Colors.SURFACE_CONTAINER,
            color=ft.Colors.ON_PRIMARY if primary else ft.Colors.ON_SURFACE,
            shape=ft.RoundedRectangleBorder(radius=4),
            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            text_style=ft.TextStyle(size=12, weight=ft.FontWeight.W_500),
            side={
                ft.ControlState.DEFAULT: ft.BorderSide(1, _RULE),
                ft.ControlState.FOCUSED: ft.BorderSide(2, ft.Colors.SECONDARY),
            },
            icon_size=14,
            animation_duration=100,
        ),
    )


def _inset(content: ft.Control, *, compact: bool = False) -> ft.Container:
    return ft.Container(
        content, padding=ft.Padding.symmetric(horizontal=10 if compact else 14, vertical=7)
    )


def _pane(
    title: str,
    icon: ft.IconData,
    *sections: ft.Control,
    meta: ft.Control | None = None,
    compact: bool = False,
) -> ft.Container:
    header = ft.Row(
        [
            *([] if compact else [ft.Icon(icon, size=16, color=ft.Colors.PRIMARY)]),
            ft.Container(_title(title), expand=True),
            *([meta] if meta is not None else []),
        ],
        spacing=6,
    )
    content: list[ft.Control] = [_inset(header, compact=compact)]
    for section in sections:
        if not compact:
            content.append(ft.Divider(height=1, thickness=1, color=_RULE))
        content.append(section)
    return ft.Container(
        ft.Column(content, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        bgcolor=_SURFACE,
        border=ft.Border.all(1, _RULE),
        border_radius=6,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )


def _measure(label: str, value: str, detail: str, *, compact: bool) -> ft.Control:
    count = _title(value, 16 if compact else 20)
    if label == "High-risk topics":
        count.color = ft.Colors.ERROR
    if compact:
        return ft.Container(
            ft.Column([_small(label), count], spacing=4),
            col=6,
            padding=10,
            bgcolor=_SURFACE,
            border=ft.Border.all(1, _RULE),
            border_radius=6,
        )
    return ft.Container(
        ft.Row(
            [
                ft.Column(
                    [_small(label.upper()), _small(detail)],
                    spacing=0,
                    expand=True,
                ),
                count,
            ],
            spacing=6,
        ),
        expand=True,
        padding=ft.Padding.symmetric(horizontal=14, vertical=6),
    )


def _metrics(summary: DashboardSummary, *, compact: bool) -> ft.Control:
    values = (
        ("Active courses", str(summary.course_count), ""),
        (
            "Learning topics",
            str(summary.topic_count),
            f"{summary.assessed_topic_count} assessed · "
            f"{summary.unassessed_topic_count} unassessed",
        ),
        ("Average mastery", percent(summary.average_mastery_percent), "Assessed topics"),
        (
            "High-risk topics",
            str(summary.high_risk_topic_count),
            "Immediate review" if summary.high_risk_topic_count else "",
        ),
    )
    cells = [_measure(*row, compact=compact) for row in values]
    if compact:
        return ft.ResponsiveRow(cells, spacing=10, run_spacing=10)
    metrics: list[ft.Control] = [cells[0]]
    for cell in cells[1:]:
        metrics.extend((ft.VerticalDivider(width=1, thickness=1, color=_RULE), cell))
    return ft.Container(
        ft.Row(metrics, spacing=0, height=42, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
        bgcolor=_SURFACE,
        border=ft.Border.all(1, _RULE),
        border_radius=6,
    )


def _risk_label(topic: RankedTopic) -> str:
    return _UNASSESSED if topic.mastery_percent is None else topic.risk_level.value


def _risk_style(label: str, dark: bool) -> tuple[str, str, str]:
    return _RISK_SKINS[label][int(dark)]


def _badge(label: str, dark: bool) -> ft.Container:
    accent, background, ink = _risk_style(label, dark)
    return ft.Container(
        ft.Row(
            [
                ft.Container(width=5, height=5, bgcolor=accent, border_radius=3),
                ft.Text(label, size=10, weight=ft.FontWeight.W_600, color=ink),
            ],
            spacing=4,
            tight=True,
        ),
        bgcolor=background,
        padding=ft.Padding.symmetric(horizontal=5, vertical=3),
        border_radius=4,
    )


def _distribution(rows: tuple[DashboardRiskRow, ...], dark: bool, compact: bool) -> ft.Container:
    segments: list[ft.Control] = []
    legend: list[ft.Control] = []
    for row in rows:
        accent, _, _ = _risk_style(row.label, dark)
        if row.count:
            segments.append(ft.Container(expand=row.count, bgcolor=accent, height=6))
        legend.append(
            ft.Row(
                [
                    ft.Container(width=7, height=7, bgcolor=accent, border_radius=4),
                    _small(f"{row.label}:"),
                    _title(str(row.count), 12),
                ],
                spacing=4,
                tight=True,
                col=6,
                tooltip=(
                    f"{row.share_percent:.1f}% of active topics"
                    if row.share_percent is not None
                    else "No active topics"
                ),
            )
        )
    return _inset(
        ft.Column(
            [
                ft.Container(
                    ft.Row(segments, spacing=2, height=6),
                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                    border_radius=4,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                ),
                ft.ResponsiveRow(legend, spacing=6, run_spacing=6)
                if compact
                else ft.Row(
                    [
                        *legend,
                        ft.TextButton(
                            "Model card",
                            url="https://github.com/Jiannxyz/Studyforge/blob/main/docs/ml/model-card.md",
                            tooltip="Training data, evaluation and model limitations",
                            style=ft.ButtonStyle(
                                padding=0, text_style=ft.TextStyle(size=11, font_family=MONO)
                            ),
                            height=20,
                        ),
                    ],
                    spacing=10,
                    wrap=True,
                    run_spacing=4,
                ),
            ],
            spacing=6,
        ),
        compact=compact,
    )


def _source(topic: RankedTopic) -> str:
    if topic.prediction is None:
        return "Unavailable"
    return "ML Model" if topic.prediction.source == RiskSource.MODEL else "Rule Fallback"


def _topic_link(ctx: ScreenContext, topic: RankedTopic) -> ft.Control:
    if ctx.can_open("ai"):
        return _button(
            "Practice",
            lambda: ctx.run(
                lambda: ctx.go(
                    "ai", course_id=topic.course_id, topic_id=topic.topic_id, ai_task=AITask.QUIZ
                )
            ),
        )
    if ctx.can_open("topics"):
        return _button(
            "Review",
            lambda: ctx.run(
                lambda: ctx.go("topics", course_id=topic.course_id, topic_id=topic.topic_id)
            ),
        )
    return _small("—")


def _table(
    ctx: ScreenContext, topics: list[RankedTopic], *, dark: bool, compact: bool
) -> ft.Container:
    rows = []
    for topic in topics:
        label = _risk_label(topic)
        title = _title(topic.topic_title, 13)
        title.max_lines = 1
        title.overflow = ft.TextOverflow.ELLIPSIS
        title.tooltip = topic.topic_title
        line = [title]
        if not compact:
            count = topic.prediction.observations if topic.prediction is not None else None
            subtitle = _mono(
                topic.course_name
                if count is None
                else f"{topic.course_name} · {count} recent scores"
            )
            subtitle.max_lines = 1
            subtitle.overflow = ft.TextOverflow.ELLIPSIS
            subtitle.tooltip = subtitle.value
            line.append(subtitle)
        mastery = [_title(percent(topic.mastery_percent), 12)]
        if not compact and topic.mastery_percent is not None:
            accent, _, _ = _risk_style(label, dark)
            mastery.insert(
                0,
                ft.ProgressBar(
                    value=topic.mastery_percent / 100, width=40, bar_height=5, color=accent
                ),
            )
        source = _mono(_source(topic))
        if (prediction := topic.prediction) is not None:
            source.tooltip = prediction.source.value
        cells = [
            ft.DataCell(
                ft.Container(
                    ft.Column(line, spacing=0, tight=True, alignment=ft.MainAxisAlignment.CENTER),
                    width=170 if compact else 214,
                )
            ),
            ft.DataCell(ft.Row(mastery, tight=True, spacing=6)),
            ft.DataCell(_badge(label, dark)),
            ft.DataCell(source),
        ]
        if not compact:
            cells.append(ft.DataCell(_topic_link(ctx, topic)))
        rows.append(ft.DataRow(cells=cells))
    labels = (
        ("Topic", "Mastery", "Risk", "Source")
        if compact
        else ("Topic", "Mastery", "Risk", "Source", "Action")
    )
    table = ft.DataTable(
        key="topic-risk-table",
        columns=[ft.DataColumn(_small(label)) for label in labels],
        rows=rows,
        column_spacing=12 if compact else 9,
        horizontal_margin=10,
        heading_row_height=36,
        data_row_min_height=36 if compact else 45,
        data_row_max_height=36 if compact else 46,
        divider_thickness=1,
    )
    frame = ft.Container(
        ft.Row([table], scroll=ft.ScrollMode.AUTO),
        bgcolor=_INSET_SURFACE,
        margin=ft.Margin.only(left=10, right=10, bottom=10) if compact else None,
        border=ft.Border.all(1, _RULE) if compact else None,
        border_radius=6 if compact else None,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )
    if not compact:
        table.width = 620

        def fit(event: ft.LayoutSizeChangeEvent) -> None:
            width = max(620, int(event.width))
            if table.width != width:
                table.width = width
                table.update()

        frame.on_size_change = fit
    return frame


def _planner(ctx: ScreenContext, data: DashboardView, compact: bool) -> ft.Container:
    cells = [
        ft.Column([_small(label), _title(f"{minutes} min", 13)], spacing=0, expand=True)
        for label, minutes in (
            ("Allocated", data.reserved_minutes),
            ("Completed total", data.summary.completed_study_minutes),
            ("Available", data.available_minutes),
        )
    ]
    budget = data.daily_budget_minutes
    progress = min(1.0, data.reserved_minutes / budget) if budget else 0.0
    details: list[ft.Control] = [
        ft.ProgressBar(value=progress, bar_height=6),
        ft.Row(cells, spacing=8),
    ]
    if not compact:
        details.insert(0, _small(f"Daily budget · {budget} min"))
        details.append(
            _small(
                f"{data.summary.planned_session_count} planned · "
                f"{data.summary.in_progress_session_count} in progress"
            )
        )
        if ctx.can_open("planner"):
            details.append(
                _button(
                    "Adjust daily plan",
                    lambda: ctx.run(lambda: ctx.go("planner")),
                    icon=ft.Icons.EDIT_CALENDAR_OUTLINED,
                )
            )
    return _pane(
        "Study planning" if compact else "Adaptive study planner",
        ft.Icons.CALENDAR_MONTH_OUTLINED,
        _inset(ft.Column(details, spacing=8), compact=compact),
        meta=_mono(f"{budget} min budget" if compact else data.as_of_date.isoformat()),
        compact=compact,
    )


def _assistant(ctx: ScreenContext, compact: bool) -> ft.Container:
    open_action = _button("Open", lambda: ctx.run(lambda: ctx.go("ai")))
    tools = ft.ResponsiveRow(
        [
            ft.Container(
                _button(
                    label, lambda task=task: ctx.run(lambda: ctx.go("ai", ai_task=task)), icon=icon
                ),
                col=6,
            )
            for label, task, icon in (
                ("Practice quiz", AITask.QUIZ, ft.Icons.QUIZ_OUTLINED),
                ("Explain topic", AITask.EXPLAIN, ft.Icons.LIGHTBULB_OUTLINED),
                ("Summarize", AITask.SUMMARIZE, ft.Icons.ARTICLE_OUTLINED),
                ("Feedback", AITask.FEEDBACK, ft.Icons.RATE_REVIEW_OUTLINED),
            )
        ],
        spacing=4,
        run_spacing=4,
    )
    return _pane(
        "AI Study Assistant",
        ft.Icons.AUTO_AWESOME_OUTLINED,
        _inset(tools, compact=compact),
        meta=open_action,
        compact=compact,
    )


def _priorities(
    ctx: ScreenContext, topics: list[RankedTopic], *, compact: bool, dark: bool
) -> ft.Container:
    sections = []
    for topic in topics[: 1 if compact else 3]:
        linked = []
        if ctx.can_open("planner"):
            linked.append(
                _button(
                    "Open planner",
                    lambda row=topic: ctx.run(
                        lambda: ctx.go("planner", course_id=row.course_id, topic_id=row.topic_id)
                    ),
                    primary=True,
                )
            )
        if ctx.can_open("ai"):
            linked.append(_topic_link(ctx, topic))
        sections.append(
            _inset(
                ft.Column(
                    [
                        ft.Row(
                            [
                                _mono(f"#{topic.rank}"),
                                ft.Container(_title(topic.topic_title, 13), expand=True),
                                _badge(_risk_label(topic), dark),
                            ],
                            spacing=6,
                        ),
                        _small(topic.explanation),
                        *([ft.Row(linked, wrap=True, spacing=6)] if linked else []),
                    ],
                    spacing=4,
                ),
                compact=compact,
            )
        )
    return _pane(
        "Top study priority" if compact else "Recommended study priorities",
        ft.Icons.LOW_PRIORITY,
        *(sections or [_inset(muted("No recommendations match this filter."), compact=compact)]),
        compact=compact,
    )


def _assessments(
    ctx: ScreenContext, vm: DashboardViewModel, data: DashboardView, compact: bool
) -> ft.Container:
    as_of = data.as_of_date
    sessions = [
        _inset(
            ft.Column(
                [
                    _title(topic.topic_title, 13),
                    _small(f"Due {as_of + timedelta(days=topic.days_until_assessment or 0):%d %b}"),
                ],
                spacing=1,
            ),
            compact=compact,
        )
        for topic in vm.upcoming_assessments
    ]
    action = (
        _button("View all", lambda: ctx.run(lambda: ctx.go("assessments")))
        if ctx.can_open("assessments")
        else None
    )
    return _pane(
        "Upcoming assessments",
        ft.Icons.ASSIGNMENT_OUTLINED,
        *(sessions or [_inset(_small("No upcoming assessment deadlines."))]),
        meta=action,
        compact=compact,
    )


def build_dashboard_view(ctx: ScreenContext, vm: DashboardViewModel) -> ft.Column:
    """Render the Stitch overview and bind it to confirmed planning and learning data."""
    body = ft.Column(spacing=_GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    compact = isinstance(ctx.page.width, (int, float)) and ctx.page.width < COMPACT_WIDTH
    active_filter = "All"
    show_all = False
    snapshot_date = _mono("")
    search = ft.TextField(
        hint_text="Filter topics…",
        tooltip="Filter topics or course",
        prefix_icon=ft.Icons.SEARCH,
        width=172,
        height=34,
        text_size=12,
        dense=True,
        content_padding=ft.Padding.symmetric(horizontal=7, vertical=5),
        on_change=lambda _: render(),
    )
    nav = (
        [
            _button(
                "Create study plan",
                lambda: ctx.run(lambda: ctx.go("planner")),
                icon=ft.Icons.ADD,
                primary=True,
            )
        ]
        if ctx.can_open("planner")
        else []
    )
    description = "Mastery, ML risk, and daily study commitments"
    ctx.set_toolbar(
        description,
        _button("Refresh", lambda: ctx.run(refresh), icon=ft.Icons.REFRESH),
        *nav,
        compact=ft.Column(
            [
                ft.Row(
                    [
                        ft.Container(_title("Dashboard", 18), expand=True),
                        snapshot_date,
                        ft.IconButton(
                            ft.Icons.REFRESH,
                            icon_size=16,
                            width=32,
                            height=32,
                            tooltip="Refresh dashboard",
                            on_click=lambda _: ctx.run(refresh),
                        ),
                    ],
                    spacing=0,
                ),
                _small(description + "."),
                *[
                    _button(
                        "Create study plan",
                        lambda: ctx.run(lambda: ctx.go("planner")),
                        icon=ft.Icons.ADD,
                        primary=True,
                    )
                    for _ in nav
                ],
            ],
            spacing=4,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
    )

    def render() -> None:
        data = vm.dashboard
        error = feedback(vm.error)
        if data is None:
            body.controls = [error] if vm.error else [ft.ProgressBar()]
            return
        snapshot_date.value = data.as_of_date.strftime("%d %b %Y")
        dark = is_dark(ctx.page)
        risk = vm.risk_summary
        query = (search.value or "").strip().casefold() if not compact else ""
        topics = [
            row
            for row in vm.ranked_topics
            if (active_filter == "All" or _risk_label(row) == active_filter)
            and (not query or query in f"{row.topic_title} {row.course_name}".casefold())
        ]
        ml_count = sum(_source(row) == "ML Model" for row in vm.ranked_topics)
        rule_count = sum(_source(row) == "Rule Fallback" for row in vm.ranked_topics)
        choices = ("All", *(row.label for row in risk))
        selector = ft.PopupMenuButton(
            key="risk-filter",
            icon=ft.Icons.FILTER_LIST,
            icon_size=16,
            tooltip="Filter topics by risk",
            items=[
                ft.PopupMenuItem(
                    content=label,
                    checked=active_filter == label,
                    on_click=lambda _, value=label: ctx.run(lambda: select(value)),
                )
                for label in choices
            ],
        )
        meta = ft.Row(
            [_mono(f"{ml_count} ML · {rule_count} Rule"), *([selector] if compact else [])],
            spacing=3,
            tight=True,
        )
        limit = 3 if compact else 8
        sections: list[ft.Control] = [_distribution(risk, dark, compact)]
        if not compact:
            sections.append(
                _inset(
                    ft.Row(
                        [
                            ft.Row(
                                [
                                    ft.Chip(
                                        label=ft.Text(label, size=11),
                                        selected=active_filter == label,
                                        show_checkmark=False,
                                        padding=2,
                                        selected_color=ft.Colors.PRIMARY_CONTAINER,
                                        on_select=lambda _, value=label: ctx.run(
                                            lambda: select(value)
                                        ),
                                    )
                                    for label in choices
                                ],
                                spacing=4,
                                wrap=True,
                                run_spacing=4,
                            ),
                            search,
                        ],
                        wrap=True,
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        spacing=6,
                    )
                )
            )
        sections.append(
            _table(ctx, topics if show_all else topics[:limit], dark=dark, compact=compact)
        )
        if not topics:
            sections.append(_inset(_small("No topics match this filter."), compact=compact))
        if len(topics) > limit:
            sections.append(
                _button(
                    "Show fewer topics" if show_all else f"Show all {len(topics)} topics",
                    lambda: ctx.run(toggle_all),
                )
            )
        insights = _pane(
            "ML risk insights" if compact else "Machine-learning risk insights",
            ft.Icons.PSYCHOLOGY_OUTLINED,
            *sections,
            meta=meta,
            compact=compact,
        )
        priorities = _priorities(ctx, topics, compact=compact, dark=dark)
        planner = _planner(ctx, data, compact)
        assistant = [_assistant(ctx, compact)] if ctx.can_open("ai") else []
        upcoming = _assessments(ctx, vm, data, compact)
        body.controls = [error, _metrics(data.summary, compact=compact)]
        if compact:
            body.controls.extend([insights, planner, priorities, *assistant, upcoming])
        else:
            body.controls.append(
                ft.ResponsiveRow(
                    [
                        ft.Column(
                            [insights, priorities],
                            col={"xs": 12, "md": 8},
                            spacing=_GAP,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        ),
                        ft.Column(
                            [planner, *assistant, upcoming],
                            col={"xs": 12, "md": 4},
                            spacing=_GAP,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        ),
                    ],
                    spacing=_GAP,
                    run_spacing=_GAP,
                )
            )

    def select(label: str) -> None:
        nonlocal active_filter, show_all
        active_filter, show_all = label, False
        render()

    def toggle_all() -> None:
        nonlocal show_all
        show_all = not show_all
        render()

    def refresh() -> None:
        vm.refresh()
        render()

    def layout(event: ft.LayoutSizeChangeEvent) -> None:
        nonlocal compact
        new_compact = event.width < 740
        if new_compact != compact:
            compact = new_compact
            render()
            body.update()

    body.on_size_change = layout
    refresh()
    ctx.watch(render)
    return body
