"""Course list, search, and creation controls for StudyForge."""

from collections.abc import Callable
from threading import Lock

import flet as ft

from services.academic_contracts import CourseView
from viewmodels.courses import CoursesViewModel
from views.ui import ScreenContext, actions, button, confirm_delete, show_form, text_field


def _course_card(course: CourseView, commands: ft.Row | None = None) -> ft.Container:
    details = [
        ft.Text(course.code, weight=ft.FontWeight.BOLD, color=ft.Colors.PRIMARY),
        ft.Text(course.name, theme_style=ft.TextThemeStyle.TITLE_MEDIUM),
    ]
    if course.description:
        details.append(ft.Text(course.description, color=ft.Colors.ON_SURFACE_VARIANT))
    if commands is not None:
        details.append(commands)
    return ft.Container(
        content=ft.Column(details, spacing=4),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        border_radius=12,
        padding=16,
    )


def build_courses_view(
    viewmodel: CoursesViewModel, *, ctx: ScreenContext | None = None
) -> ft.Column:
    """Build a responsive Courses screen using the supplied ViewModel."""
    search = text_field(label="Search by code or name", expand=True)
    search_button = ft.Button("Search")
    course_code = text_field(label="Course code", max_length=20)
    course_name = text_field(label="Course name", max_length=100)
    description = text_field(label="Description (optional)", max_length=500, multiline=True)
    save_button = ft.Button("Add course", icon=ft.Icons.ADD)
    results = ft.Column(spacing=8)
    list_feedback = ft.Text(color=ft.Colors.ERROR, visible=False)
    save_feedback = ft.Text(visible=False)
    progress = ft.ProgressBar(visible=False)
    inputs = (search, search_button, course_code, course_name, description, save_button)
    command_lock = Lock()
    editable = ctx is None or ctx.permits("course:write")

    def inspect_course(course_id: int) -> None:
        if ctx is None:
            return
        selected = viewmodel.load_course(course_id)
        if selected is None:
            list_feedback.value = viewmodel.detail_error or "The course is unavailable."
            list_feedback.visible = True
            return
        if not editable:
            show_form(
                ctx,
                selected.code,
                [ft.Text(selected.name), ft.Text(selected.description)],
                lambda: None,
                submit_label="Done",
            )
            return
        code = text_field(label="Course code", value=selected.code, max_length=20)
        name = text_field(label="Course name", value=selected.name, max_length=100)
        notes = text_field(
            label="Description (optional)", value=selected.description, multiline=True
        )

        def save() -> str | None:
            if (
                viewmodel.update_course(
                    course_id, code.value or "", name.value or "", notes.value or ""
                )
                is None
            ):
                return viewmodel.save_error or "The course could not be saved."
            render_courses()
            ctx.notify("Course updated.")
            return None

        show_form(ctx, "Course details", [code, name, notes], save)

    def delete_course(course_id: int, code: str) -> None:
        if ctx is None:
            return

        def delete() -> str | None:
            if viewmodel.delete_course(course_id) is None:
                return viewmodel.save_error or "The course could not be deleted."
            render_courses()
            ctx.notify("Course deleted. Undo is available.")
            return None

        confirm_delete(ctx, code, delete)

    def course_commands(course: CourseView) -> ft.Row | None:
        if ctx is None:
            return None
        commands = [button("Details", lambda: ctx.run(lambda: inspect_course(course.course_id)))]
        if ctx.permits("topic:read"):
            commands.append(
                button(
                    "Topics", lambda: ctx.run(lambda: ctx.go("topics", course_id=course.course_id))
                )
            )
        if editable:
            commands.append(
                button(
                    "Delete",
                    lambda: ctx.run(lambda: delete_course(course.course_id, course.code)),
                    destructive=True,
                )
            )
        return actions(*commands)

    def render_courses() -> None:
        list_feedback.value = viewmodel.list_error or ""
        list_feedback.visible = viewmodel.list_error is not None
        results.controls = [
            _course_card(course, course_commands(course)) for course in viewmodel.courses
        ]
        if viewmodel.is_empty and not list_feedback.visible:
            message = (
                "No courses match your search."
                if viewmodel.search
                else "No courses yet. Add your first course."
            )
            results.controls.append(ft.Text(message))

    def run_command(action: Callable[[], None]) -> None:
        # Flet may dispatch synchronous handlers on different threads.
        if not command_lock.acquire(blocking=False):
            return
        try:
            progress.visible = True
            for control in inputs:
                control.disabled = True
            try:
                view.update()
                action()
            finally:
                for control in inputs:
                    control.disabled = False
                progress.visible = False
                view.update()
        finally:
            command_lock.release()

    def search_courses(_event: ft.ControlEvent) -> None:
        def action() -> None:
            viewmodel.load_courses(search.value or "")
            render_courses()

        if ctx is None:
            run_command(action)
        else:
            ctx.run(action)

    def add_course(_event: ft.ControlEvent) -> None:
        def action() -> None:
            saved = viewmodel.create_course(
                course_code.value or "", course_name.value or "", description.value or ""
            )
            if saved is None:
                save_feedback.value = viewmodel.save_error or ""
                save_feedback.color = ft.Colors.ERROR
            else:
                course_code.value = course_name.value = description.value = ""
                save_feedback.value = f"Saved {saved.record.code}."
                save_feedback.color = ft.Colors.PRIMARY
            save_feedback.visible = bool(save_feedback.value)
            render_courses()

        if ctx is None:
            run_command(action)
        else:
            ctx.run(action)

    search.on_submit = search_courses
    search_button.on_click = search_courses
    save_button.on_click = add_course
    view = ft.Column(
        [
            ft.Text("Courses", theme_style=ft.TextThemeStyle.HEADLINE_MEDIUM),
            progress,
            ft.ResponsiveRow(
                controls=[
                    ft.Column(
                        [ft.Row([search, search_button]), list_feedback, results],
                        col={"xs": 12, "md": 7},
                        spacing=12,
                    ),
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text("Add a course", theme_style=ft.TextThemeStyle.TITLE_LARGE),
                                course_code,
                                course_name,
                                description,
                                save_button,
                                save_feedback,
                            ],
                            spacing=12,
                        ),
                        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                        visible=editable,
                        border_radius=12,
                        padding=16,
                        col={"xs": 12, "md": 5},
                    ),
                ],
                spacing=16,
                run_spacing=20,
            ),
        ],
        spacing=16,
        expand=ctx is None,
        scroll=ft.ScrollMode.AUTO if ctx is None else None,
    )
    if not viewmodel.has_loaded:
        viewmodel.load_courses()
    search.value = viewmodel.search
    render_courses()
    if ctx is not None:
        ctx.watch(render_courses)
    return view
