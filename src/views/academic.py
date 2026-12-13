"""Course-scoped topic and assessment screens."""

from collections.abc import Callable
from datetime import date

import flet as ft

from services.academic_contracts import AssessmentResultView, TopicView
from services.application_errors import ApplicationError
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
    panel,
    parse_optional_date,
    percent,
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


class AcademicPicker:
    """Select records from the current account's course and topic lists."""

    def __init__(
        self, ctx: ScreenContext, workspace: AcademicWorkspace, *, include_topics: bool
    ) -> None:
        self._ctx = ctx
        self._services = workspace.services
        self._include_topics = include_topics
        self._changed: Callable[[], None] = lambda: None
        self.error = feedback()
        self.courses = dropdown("Course", ())
        self.topics = dropdown("Topic", ())
        self._course_name = muted("")
        self._topic_name = muted("")
        self._course_labels: dict[str, str] = {}
        self._topic_labels: dict[str, str] = {}
        self.courses.on_select = lambda _: ctx.run(self._choose_course)
        self.topics.on_select = lambda _: ctx.run(self._choose_topic)
        self.controls = [self.error, self.courses, self._course_name]
        if include_topics:
            self.controls.extend((self.topics, self._topic_name))
        self.refresh()

    @property
    def course_id(self) -> int | None:
        """Return the selected authorized course."""
        return int(self.courses.value) if self.courses.value else None

    @property
    def topic_id(self) -> int | None:
        """Return the selected authorized topic."""
        return int(self.topics.value) if self.topics.value else None

    def on_change(self, command: Callable[[], None]) -> None:
        """Install the callback for scope changes."""
        self._changed = command

    def refresh(self) -> None:
        """Reload course and topic choices, preserving active selections."""
        try:
            courses = self._services.courses.list_courses()
            self._course_labels = {str(course.course_id): course.name for course in courses}
            self.courses.options = [
                ft.DropdownOption(
                    str(course.course_id),
                    course.code,
                    content=ft.Text(f"{course.code} · {course.name}"),
                )
                for course in courses
            ]
            keys = {course.course_id for course in courses}
            candidate = self._ctx.course_id
            chosen = candidate if candidate in keys else (courses[0].course_id if courses else None)
            self.courses.value = str(chosen) if chosen is not None else None
            self._load_topics()
        except ApplicationError as exc:
            self.error.value = str(exc)
            self.error.visible = True
            return
        self.error.visible = False
        self.error.value = ""

    def _load_topics(self) -> None:
        self._course_name.value = self._course_labels.get(self.courses.value or "", "")
        self._course_name.visible = bool(self._course_name.value)
        if not self._include_topics:
            self._ctx.course_id = self.course_id
            return
        course = self.course_id
        topics = self._services.topics.list_topics(course) if course is not None else []
        self._topic_labels = {str(row.topic_id): row.title for row in topics}
        self.topics.options = [ft.DropdownOption(str(row.topic_id), row.title) for row in topics]
        keys = {row.topic_id for row in topics}
        candidate = self._ctx.topic_id
        chosen = candidate if candidate in keys else (topics[0].topic_id if topics else None)
        self.topics.value = str(chosen) if chosen is not None else None
        self._ctx.course_id = course
        self._ctx.topic_id = chosen
        self._show_topic_name()

    def _show_topic_name(self) -> None:
        self._topic_name.value = self._topic_labels.get(self.topics.value or "", "")
        self._topic_name.visible = bool(self._topic_name.value)

    def _choose_course(self) -> None:
        self._ctx.course_id = self.course_id
        self._ctx.topic_id = None
        self._load_topics()
        self._changed()

    def _choose_topic(self) -> None:
        self._ctx.topic_id = self.topic_id
        self._show_topic_name()
        self._changed()


def build_topics_view(ctx: ScreenContext, workspace: AcademicWorkspace) -> ft.Column:
    """Manage the selected course's topics using the existing ViewModel."""
    vm = workspace.topics
    picker = AcademicPicker(ctx, workspace, include_topics=False)
    search = text_field(label="Search topics", value=vm.search)
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    editable = ctx.permits("topic:write")

    def edit(record: TopicView | None = None) -> None:
        if picker.course_id is None:
            return
        if record is not None:
            loaded = vm.load_topic(record.topic_id)
            if loaded is None:
                render()
                return
            record = loaded
        title = text_field(
            label="Topic title", value=record.title if record else "", max_length=100
        )
        difficulty = dropdown(
            "Difficulty",
            ((str(i), str(i)) for i in range(1, 6)),
            value=str(record.difficulty) if record else "3",
        )
        deadline, deadline_row = date_field(
            ctx,
            "Assessment deadline (optional)",
            record.next_assessment_on if record else None,
        )
        title.disabled = difficulty.disabled = deadline.disabled = not editable
        deadline_row.controls[1].disabled = not editable

        def save() -> str | None:
            if not editable:
                return None
            course_id = picker.course_id
            if course_id is None:
                return "Select a course."
            values = (
                title.value or "",
                whole_number(difficulty.value, "difficulty"),
                parse_optional_date(deadline.value),
            )
            result = (
                vm.update_topic(record.topic_id, *values)
                if record
                else vm.create_topic(course_id, *values)
            )
            render()
            if result is None:
                return vm.save_error or "The topic could not be saved."
            ctx.notify("Topic saved.")
            return None

        details = []
        if record is not None:
            details.extend(
                [
                    actions(risk_badge(record.risk_level)),
                    mastery_meter(record.mastery_percent, record.mastery_state),
                ]
            )
            if record.prediction is not None:
                details.append(prediction_evidence(record.prediction))
        show_form(
            ctx,
            "Topic details" if record else "Add topic",
            [title, difficulty, deadline_row, *details],
            save,
            submit_label="Save" if editable else "Done",
        )

    def delete(record: TopicView) -> None:
        def remove() -> str | None:
            result = vm.delete_topic(record.topic_id)
            render()
            if result is None:
                return vm.save_error or "The topic could not be deleted."
            ctx.notify("Topic deleted. Undo is available.")
            return None

        confirm_delete(ctx, record.title, remove)

    def render() -> None:
        course_id = picker.course_id
        body.controls = [feedback(vm.list_error), feedback(vm.detail_error)]
        if course_id is None:
            body.controls.append(muted("Add a course before managing topics."))
            return
        if vm.course_id != course_id or not vm.topics:
            body.controls.append(muted("No topics match the selected course and search."))
            return
        for record in vm.topics:
            commands = [button("Details", lambda record=record: ctx.run(lambda: edit(record)))]
            if ctx.permits("assessment:read"):
                commands.append(
                    button(
                        "Assessments",
                        lambda record=record: ctx.run(
                            lambda: ctx.go(
                                "assessments", course_id=record.course_id, topic_id=record.topic_id
                            )
                        ),
                    )
                )
            if editable:
                commands.append(
                    button(
                        "Delete",
                        lambda record=record: ctx.run(lambda: delete(record)),
                        destructive=True,
                    )
                )
            if ctx.permits("session:read"):
                commands.append(button("Study planner", lambda: ctx.run(lambda: ctx.go("planner"))))
            if workspace.ai is not None and ctx.permits("topic:read"):
                commands.append(
                    button(
                        "Practice this topic",
                        lambda record=record: ctx.run(
                            lambda: ctx.go(
                                "ai", course_id=record.course_id, topic_id=record.topic_id
                            )
                        ),
                    )
                )
            body.controls.append(
                risk_panel(
                    record.risk_level,
                    section_title(record.title),
                    actions(risk_badge(record.risk_level)),
                    muted(
                        f"Difficulty {record.difficulty}/5 · "
                        f"Deadline {record.next_assessment_on or 'not set'}",
                    ),
                    mastery_meter(record.mastery_percent, record.mastery_state),
                    *([prediction_evidence(record.prediction)] if record.prediction else []),
                    actions(*commands),
                )
            )

    def load() -> None:
        course_id = picker.course_id
        if course_id is not None:
            vm.load_topics(course_id, search.value or "")
        add_button.disabled = course_id is None
        render()

    add_button = button("Add topic", lambda: ctx.run(edit), icon=ft.Icons.ADD, primary=True)
    add_button.visible = editable
    search.on_submit = lambda _: ctx.run(load)
    picker.on_change(load)
    load()
    ctx.watch(load)
    return ft.Column(
        [
            heading("Topics"),
            panel(
                section_title("Find a study topic", ft.Icons.SEARCH),
                *picker.controls,
                search,
                actions(
                    button("Search", lambda: ctx.run(load), icon=ft.Icons.SEARCH),
                    add_button,
                ),
            ),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


def build_assessments_view(ctx: ScreenContext, workspace: AcademicWorkspace) -> ft.Column:
    """Record and correct assessment history for an authorized topic."""
    vm = workspace.assessments
    picker = AcademicPicker(ctx, workspace, include_topics=True)
    search = text_field(label="Search assessments", value=vm.search)
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    editable = ctx.permits("assessment:write")

    def edit(record: AssessmentResultView | None = None, *, retake: bool = False) -> None:
        topic_id = picker.topic_id
        if topic_id is None:
            return
        if record is not None:
            loaded = vm.load_result(record.result_id)
            if loaded is None:
                render()
                return
            record = loaded
        name = text_field(label="Assessment name", value=record.assessment_name if record else "")
        name.disabled = retake
        attempt = text_field(
            label="Attempt number",
            value=str(record.attempt_no if record else 1),
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        day, day_row = date_field(
            ctx,
            "Assessment date",
            record.attempted_on if record and not retake else date.today(),
        )
        score = text_field(
            label="Score (%)",
            value=str(record.score_percent) if record and not retake else "",
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        def save() -> str | None:
            try:
                grade = float(score.value or "")
            except ValueError:
                return "Enter a numeric score between 0 and 100."
            attempted_on = required_date(day.value)
            if record is not None and retake:
                result = vm.record_retake(record.result_id, attempted_on, grade)
            else:
                values = (
                    name.value or "",
                    attempted_on,
                    grade,
                    whole_number(attempt.value, "attempt number"),
                )
                result = (
                    vm.update_assessment_result(record.result_id, *values)
                    if record
                    else vm.record_assessment_result(topic_id, *values)
                )
            render()
            if result is None:
                return vm.save_error or "The assessment could not be saved."
            ctx.notify("Assessment saved.")
            return None

        title = (
            "Record retake" if retake else "Correct assessment" if record else "Record assessment"
        )
        attempt_control = (
            muted("The next attempt number is assigned when you save.") if retake else attempt
        )
        show_form(ctx, title, [name, attempt_control, day_row, score], save)

    def delete(record: AssessmentResultView) -> None:
        def remove() -> str | None:
            result = vm.delete_assessment_result(record.result_id)
            render()
            if result is None:
                return vm.save_error or "The assessment could not be deleted."
            ctx.notify("Assessment deleted. Undo is available.")
            return None

        confirm_delete(ctx, f"{record.assessment_name} (attempt {record.attempt_no})", remove)

    def render() -> None:
        body.controls = [feedback(vm.list_error), feedback(vm.detail_error)]
        if picker.topic_id is None:
            body.controls.append(muted("Select a course with a topic to see assessment history."))
            return
        if vm.topic_id != picker.topic_id or not vm.results:
            body.controls.append(
                muted(
                    "No attempts match the search."
                    if (search.value or "").strip()
                    else "This topic is unassessed. Record the first attempt to begin its history."
                )
            )
            return
        for record in vm.results:
            commands = []
            if editable:
                commands = [
                    button("Correct", lambda record=record: ctx.run(lambda: edit(record))),
                    button(
                        "Retake", lambda record=record: ctx.run(lambda: edit(record, retake=True))
                    ),
                    button(
                        "Delete",
                        lambda record=record: ctx.run(lambda: delete(record)),
                        destructive=True,
                    ),
                ]
            body.controls.append(
                panel(
                    section_title(record.assessment_name),
                    ft.Text(f"{percent(record.score_percent)} · Attempt {record.attempt_no}"),
                    ft.ProgressBar(value=record.score_percent / 100),
                    muted(
                        record.attempted_on.strftime("%d %b %Y")
                        + (" · Retake" if record.attempt_no > 1 else "")
                    ),
                    *([actions(*commands)] if commands else []),
                )
            )

    def load() -> None:
        if picker.topic_id is not None:
            vm.load_results(picker.topic_id, search.value or "")
        add_button.disabled = picker.topic_id is None
        render()

    add_button = button("Record assessment", lambda: ctx.run(edit), icon=ft.Icons.ADD, primary=True)
    add_button.visible = editable
    search.on_submit = lambda _: ctx.run(load)
    picker.on_change(load)
    load()
    ctx.watch(load)
    return ft.Column(
        [
            heading("Assessments"),
            panel(
                section_title("Assessment history", ft.Icons.ASSIGNMENT_OUTLINED),
                *picker.controls,
                search,
                actions(
                    button("Search", lambda: ctx.run(load), icon=ft.Icons.SEARCH),
                    add_button,
                ),
            ),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
