"""Adaptive plan and study-session presentation."""

from datetime import date

import flet as ft

from services.academic_contracts import (
    ActivityRecommendation,
    PlanAllocation,
    PlanSubmissionView,
    RankedTopic,
    SessionStatus,
    StudyActivity,
    StudySessionView,
)
from services.application_errors import ApplicationError
from views.academic import AcademicPicker
from views.ui import (
    GAP,
    ScreenContext,
    actions,
    button,
    confirm_delete,
    date_field,
    dropdown,
    feedback,
    heading,
    mastery_meter,
    muted,
    page_header,
    panel,
    parse_optional_date,
    prediction_evidence,
    required_date,
    risk_badge,
    risk_panel,
    section_title,
    show_form,
    text_field,
    whole_number,
)
from workspace import AcademicWorkspace


def build_planner_view(ctx: ScreenContext, workspace: AcademicWorkspace) -> ft.Column:
    """Request a read-only adaptive preview and save it explicitly."""
    vm = workspace.planner
    planner = workspace.services.planner
    draft = vm.preview
    day, day_row = date_field(ctx, "Plan date", draft.plan_date if draft else date.today())
    budget = text_field(
        label="Minute budget override (optional)",
        value=str(draft.budget_minutes)
        if draft and draft.budget_minutes != vm.default_budget_minutes
        else "",
        keyboard_type=ft.KeyboardType.NUMBER,
    )
    saved_budget = muted("")
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    plan_preview = ft.Column(
        spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, col={"xs": 12, "md": 7}
    )
    editable = ctx.permits("session:write")
    submitted: list[PlanSubmissionView] = []
    submission_error: str | None = None

    def activity_details(
        topic_id: int, activity: ActivityRecommendation | None
    ) -> list[ft.Control]:
        if activity is None:
            return []
        details: list[ft.Control] = [section_title(activity.kind.value), muted(activity.reason)]
        if (
            activity.kind is StudyActivity.RETRIEVAL_PRACTICE
            and workspace.ai is not None
            and ctx.permits("topic:read")
        ):
            details.append(
                actions(
                    button(
                        "Practice this topic",
                        lambda: ctx.run(lambda: ctx.go("ai", topic_id=topic_id)),
                    )
                )
            )
        return details

    def recommendation(row: RankedTopic) -> ft.Container:
        details = [
            section_title(f"{row.rank}. {row.topic_title}"),
            actions(risk_badge(row.risk_level)),
            muted(f"{row.course_name} · {row.priority_percent:.1f}% priority"),
            mastery_meter(row.mastery_percent, row.mastery_state),
            *activity_details(row.topic_id, row.activity),
            ft.Text(row.explanation),
        ]
        if row.prediction is not None:
            details.append(prediction_evidence(row.prediction))
        return risk_panel(row.risk_level, *details)

    def allocation(row: PlanAllocation) -> ft.Container:
        return panel(
            section_title(row.topic_title),
            muted(f"{row.allocated_minutes} min · {row.priority_percent:.1f}% priority"),
            *activity_details(row.topic_id, row.activity),
            ft.Text(row.explanation),
        )

    def load_submissions() -> None:
        nonlocal submission_error
        try:
            submitted[:] = planner.list_plan_submissions()
        except ApplicationError as exc:
            submission_error = str(exc)
        else:
            submission_error = None

    def discard(_: ft.ControlEvent) -> None:
        vm.invalidate_preview()
        render()
        ctx.page.update()

    def preview() -> None:
        override = (
            whole_number(budget.value, "minute budget") if (budget.value or "").strip() else None
        )
        vm.preview_plan(required_date(day.value), override)
        render()

    def save() -> None:
        result = vm.save_plan()
        if result is not None:
            ctx.notify(
                f"Saved {len(result.sessions)} sessions totaling {result.allocated_minutes} min."
            )
        render()

    def submit() -> None:
        ref = vm.last_saved_preview_ref
        if ref is None:
            return

        def confirm() -> str | None:
            submission = planner.submit_plan(ref)
            vm.last_saved_preview_ref = None
            load_submissions()
            render()
            ctx.notify(f"Plan #{submission} submitted for review.")
            return None

        show_form(
            ctx,
            "Submit saved plan",
            [muted("Send the saved plan to an assigned adviser.")],
            confirm,
            submit_label="Submit",
        )

    def render() -> None:
        saved_budget.value = f"Saved daily budget: {vm.default_budget_minutes} min"
        data = vm.preview
        plan_preview.controls = [feedback(vm.preview_error), feedback(vm.save_error)]
        if data is None:
            plan_preview.controls.append(
                panel(
                    section_title("Plan preview", ft.Icons.ASSIGNMENT),
                    muted("Choose a date and generate a preview to see your allocated study time."),
                )
            )
        else:
            plan_preview.controls.append(
                panel(
                    section_title(f"Preview for {data.plan_date:%d %b %Y}", ft.Icons.ASSIGNMENT),
                    muted(
                        f"{data.budget_minutes} min budget · {data.reserved_minutes} reserved · "
                        f"{data.available_minutes} available"
                    ),
                    ft.Text(
                        f"{data.allocated_minutes} min allocated · "
                        f"{data.unallocated_minutes} min unallocated",
                        theme_style=ft.TextThemeStyle.TITLE_MEDIUM,
                    ),
                    *(
                        [allocation(row) for row in data.allocations]
                        or [muted("No study time can be allocated for this plan.")]
                    ),
                    highlight=True,
                )
            )
        save_button.disabled = not vm.can_save
        submit_button.visible = editable and vm.last_saved_preview_ref is not None
        controls = [
            feedback(vm.ranking_error),
            section_title("Adaptive priority queue", ft.Icons.LOW_PRIORITY),
            *(
                [recommendation(row) for row in vm.ranked_topics]
                or [panel(muted("Add a topic to see adaptive recommendations."))]
            ),
            feedback(submission_error),
        ]
        if submitted:
            controls.append(
                panel(
                    section_title("Submitted plans", ft.Icons.SEND_OUTLINED),
                    *[
                        ft.Text(
                            f"#{row.submission_id} · {row.plan_date:%d %b %Y} · "
                            + (row.decision or "Pending review").replace("_", " ").capitalize()
                        )
                        for row in submitted
                    ],
                )
            )
        body.controls = controls

    save_button = button("Save plan", lambda: ctx.run(save), icon=ft.Icons.SAVE, primary=True)
    submit_button = button(
        "Submit saved plan", lambda: ctx.run(submit), icon=ft.Icons.SEND_OUTLINED
    )
    save_button.visible = editable
    day.on_change = budget.on_change = discard
    if ctx.permits("topic:read"):
        vm.load_rankings()
    load_submissions()
    render()
    ctx.watch(render)
    return ft.Column(
        [
            page_header("Study planner", "Allocate study time to your highest-priority topics."),
            ft.ResponsiveRow(
                [
                    panel(
                        section_title("Daily study plan", ft.Icons.CALENDAR_MONTH_OUTLINED),
                        day_row,
                        saved_budget,
                        budget,
                        actions(
                            button(
                                "Generate preview",
                                lambda: ctx.run(preview),
                                icon=ft.Icons.AUTO_AWESOME,
                            ),
                            save_button,
                            submit_button,
                            button("Study sessions", lambda: ctx.run(lambda: ctx.go("sessions"))),
                        ),
                        col={"xs": 12, "md": 5},
                    ),
                    plan_preview,
                ],
                spacing=GAP,
                run_spacing=GAP,
            ),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


_STATUS_LABELS = {
    SessionStatus.PLANNED: "Planned",
    SessionStatus.IN_PROGRESS: "In progress",
    SessionStatus.COMPLETED: "Completed",
    SessionStatus.MISSED: "Missed",
}
_NEXT_ACTIONS = {
    SessionStatus.IN_PROGRESS: "Start",
    SessionStatus.COMPLETED: "Complete",
    SessionStatus.MISSED: "Mark missed",
}


def build_sessions_view(ctx: ScreenContext, workspace: AcademicWorkspace) -> ft.Column:
    """Schedule, filter, and manage explicit study-session transitions."""
    vm = workspace.planner
    editable = ctx.permits("session:write")
    day, day_row = date_field(ctx, "Filter date (optional)", vm.sessions_on_date)
    status = dropdown(
        "Filter status",
        [("all", "All statuses"), *((str(key), label) for key, label in _STATUS_LABELS.items())],
        value=str(vm.sessions_status) if vm.sessions_status else "all",
    )
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    topics: dict[int, str] = {}

    def name(topic_id: int) -> str:
        if topic_id not in topics:
            try:
                topics[topic_id] = workspace.services.topics.get_topic(topic_id).title
            except ApplicationError:
                return f"Topic #{topic_id}"
        return topics[topic_id]

    def schedule(record: StudySessionView | None = None) -> None:
        picker = AcademicPicker(ctx, workspace, include_topics=True) if record is None else None
        scheduled, scheduled_row = date_field(
            ctx,
            "Session date",
            record.scheduled_date if record else date.today(),
        )
        duration = text_field(
            label="Planned minutes",
            value=str(record.planned_minutes) if record else "",
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        def save() -> str | None:
            target = picker.topic_id if picker is not None else None
            values = (
                required_date(scheduled.value),
                whole_number(duration.value, "planned minutes"),
            )
            if record is not None:
                saved = vm.reschedule_session(record.session_id, *values)
            elif target is not None:
                saved = vm.create_session(target, *values)
            else:
                return "Choose a topic."
            render()
            if saved is None:
                return vm.session_save_error or "The session could not be saved."
            ctx.notify("Session saved.")
            return None

        controls = [*picker.controls] if picker else [ft.Text(name(record.topic_id))]
        if record and record.status is SessionStatus.MISSED:
            controls.append(muted("The original missed session stays in history."))
        show_form(
            ctx,
            "Reschedule session" if record else "Schedule session",
            [*controls, scheduled_row, duration],
            save,
        )

    def transition(record: StudySessionView, target: SessionStatus) -> None:
        current = vm.load_session(record.session_id)
        if current is None:
            render()
            return
        label = _NEXT_ACTIONS[target]
        minutes = text_field(label="Actual study minutes", keyboard_type=ft.KeyboardType.NUMBER)

        def confirm() -> str | None:
            actual = (
                whole_number(minutes.value, "actual study minutes")
                if target is SessionStatus.COMPLETED
                else None
            )
            result = vm.change_session_status(current.session_id, target, actual)
            render()
            if result is None:
                return vm.session_save_error or "The session could not be updated."
            ctx.notify(f"Session marked {_STATUS_LABELS[target].lower()}.")
            return None

        show_form(
            ctx,
            f"{label} session",
            [
                ft.Text(name(record.topic_id)),
                *([minutes] if target is SessionStatus.COMPLETED else []),
            ],
            confirm,
            submit_label=label,
        )

    def delete(record: StudySessionView) -> None:
        def remove() -> str | None:
            result = vm.delete_session(record.session_id)
            render()
            if result is None:
                return vm.session_save_error or "The session could not be deleted."
            ctx.notify("Session deleted. Undo is available.")
            return None

        confirm_delete(ctx, f"session #{record.session_id}", remove)

    def details(record: StudySessionView) -> None:
        current = vm.load_session(record.session_id)
        if current is None:
            render()
            return
        values = [
            ft.Text(name(current.topic_id)),
            ft.Text(f"{current.scheduled_date:%d %b %Y} · {_STATUS_LABELS[current.status]}"),
            ft.Text(f"Planned: {current.planned_minutes} min"),
        ]
        if current.actual_minutes is not None:
            values.append(ft.Text(f"Actual: {current.actual_minutes} min"))
        if current.outcome_at:
            values.append(muted(current.outcome_at.astimezone().strftime("%d %b %Y, %H:%M")))
        if current.rescheduled_from_id is not None:
            values.append(muted(f"Replaces missed session #{current.rescheduled_from_id}"))
        show_form(ctx, "Session details", values, lambda: None, submit_label="Done")

    def render() -> None:
        body.controls = [feedback(vm.session_error), feedback(vm.session_detail_error)]
        if not vm.sessions and vm.session_error is None:
            body.controls.append(muted("No sessions match these filters."))
        for record in vm.sessions:
            commands = [button("Details", lambda record=record: ctx.run(lambda: details(record)))]
            if editable:
                for target in vm.available_transitions(record, as_of=date.today()):
                    commands.append(
                        button(
                            _NEXT_ACTIONS[target],
                            lambda record=record, target=target: ctx.run(
                                lambda: transition(record, target)
                            ),
                        )
                    )
                if record.status in (SessionStatus.PLANNED, SessionStatus.MISSED):
                    commands.append(
                        button(
                            "Reschedule",
                            lambda record=record: ctx.run(lambda: schedule(record)),
                        )
                    )
                commands.append(
                    button(
                        "Delete",
                        lambda record=record: ctx.run(lambda: delete(record)),
                        destructive=True,
                    )
                )
            minutes = f"{record.planned_minutes} min planned"
            if record.actual_minutes is not None:
                minutes += f" · {record.actual_minutes} min actual"
            overdue = " · Overdue" if record.is_overdue(date.today()) else ""
            body.controls.append(
                panel(
                    ft.Text(name(record.topic_id), weight=ft.FontWeight.W_600),
                    ft.Text(
                        f"{record.scheduled_date:%d %b %Y} · "
                        f"{_STATUS_LABELS[record.status]}{overdue}"
                    ),
                    muted(minutes),
                    actions(*commands),
                )
            )

    def load() -> None:
        selected = status.value
        vm.load_sessions(
            on_date=parse_optional_date(day.value),
            status=SessionStatus(selected) if selected and selected != "all" else None,
        )
        render()

    def refresh() -> None:
        topics.clear()
        vm.refresh_sessions()
        render()

    load()
    ctx.watch(refresh)
    controls = [button("Apply filters", lambda: ctx.run(load), icon=ft.Icons.FILTER_LIST)]
    if editable:
        controls.append(button("Schedule session", lambda: ctx.run(schedule), primary=True))
    return ft.Column(
        [
            heading("Study sessions"),
            panel(
                section_title("Session schedule", ft.Icons.SCHEDULE_OUTLINED),
                day_row,
                status,
                actions(*controls),
            ),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
