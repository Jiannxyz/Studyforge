"""Responsive presentation for the four educational AI tools."""

import flet as ft

from services.ai_port import AIRequest, AITask
from services.application_errors import ValidationError
from viewmodels.ai_assistant import AIAssistantViewModel
from views.ui import (
    DISPLAY,
    EMBER,
    GAP,
    ScreenContext,
    actions,
    button,
    button_style,
    dropdown,
    feedback,
    heading,
    mastery_meter,
    muted,
    panel,
    prediction_evidence,
    risk_badge,
    section_title,
    text_field,
    whole_number,
)


def build_ai_assistant(ctx: ScreenContext, vm: AIAssistantViewModel) -> ft.Column:
    """Open one account's assistant using its existing live workspace."""
    vm.load_topics()
    task_values = tuple(AITask)
    selected = ctx.topic_id if ctx.topic_id in vm.topics else next(iter(vm.topics), None)
    vm.select(selected, AITask.QUIZ)
    topic = dropdown(
        "Topic",
        ((str(key), f"{row.title} · {course}") for key, (course, row) in vm.topics.items()),
        value=str(selected) if selected is not None else None,
    )
    learning_context = ft.Column(spacing=8)
    material = text_field(label="Learning notes or context", multiline=True, max_length=6000)
    question = text_field(label="Your question", max_length=1000)
    answer = text_field(label="Your response", multiline=True, max_length=2000)
    count = text_field(label="Question count (1–6)", value="3", max_length=1)
    difficulty = dropdown(
        "Difficulty",
        ((choice, choice) for choice in ("Introductory", "Intermediate", "Advanced")),
        value="Intermediate",
    )
    practice = dropdown("Practice question", ())
    consent = ft.Checkbox(label="Allow external processing", value=False)
    message = feedback()
    progress = ft.ProgressBar(visible=False)
    status = muted("")
    questions = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=GAP)
    summary = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=GAP)
    answer_groups: list[ft.RadioGroup] = []
    shown_result = None
    tabs = ft.Tabs(
        length=len(task_values),
        content=ft.TabBar(
            [ft.Tab(label=task.value) for task in task_values],
            indicator_color=EMBER,
            indicator_thickness=3,
            label_color=ft.Colors.ON_SURFACE,
            unselected_label_color=ft.Colors.ON_SURFACE_VARIANT,
            label_text_style=ft.TextStyle(font_family=DISPLAY, weight=ft.FontWeight.W_700),
            divider_color=ft.Colors.OUTLINE_VARIANT,
        ),
    )

    def render() -> None:
        nonlocal shown_result
        if vm.closed:
            return
        task = vm.task
        result = vm.result
        learning_context.controls = []
        if vm.topic_id in vm.topics:
            _, record = vm.topics[vm.topic_id]
            learning_context.controls.extend(
                [actions(risk_badge(record.risk_level)), mastery_meter(record.mastery_percent)]
            )
            if record.prediction is not None:
                learning_context.controls.append(prediction_evidence(record.prediction))
        learning_context.visible = bool(learning_context.controls)
        material.visible = task in (AITask.QUIZ, AITask.EXPLAIN, AITask.SUMMARIZE)
        question.visible = task == AITask.EXPLAIN
        practice.visible = answer.visible = task == AITask.FEEDBACK
        count.visible = task == AITask.QUIZ
        difficulty.visible = task in (AITask.QUIZ, AITask.EXPLAIN)
        for control in (topic, tabs, generate_button, saved_button):
            control.disabled = vm.loading or not vm.topics
        progress.visible = vm.loading
        message.value = vm.error or ""
        message.visible = bool(vm.error)
        saving_allowed = ctx.permits("assessment:write")
        if result is not shown_result:
            shown_result = result
            answer_groups.clear()
            questions.controls = []
            if result is not None:
                for number, item in enumerate(result.questions, 1):
                    choices = ft.RadioGroup(
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Radio(value=str(index), tooltip=option),
                                        ft.Text(option, expand=True),
                                    ]
                                )
                                for index, option in enumerate(item.options)
                            ]
                        )
                    )
                    answer_groups.append(choices)
                    questions.controls.append(
                        panel(section_title(f"{number}. {item.question}"), choices)
                    )
        status.visible = result is not None
        summary.controls = []
        if result is None:
            return
        freshness = "Saved response" if result.cached else "New response"
        stamp = result.generated_at.astimezone().strftime("%d %b %Y, %H:%M %Z")
        status.value = f"{freshness} · {stamp} · {result.provider} / {result.model}"
        for title, entries in result.sections:
            summary.controls.append(
                panel(
                    section_title(title),
                    *(ft.Text(entry, selectable=True) for entry in entries),
                )
            )
        if result.questions and vm.score is None:
            summary.controls.append(actions(button("Check answers", lambda: ctx.run(grade))))
        elif result.questions:
            for group in answer_groups:
                group.disabled = True
            summary.controls.extend(
                [
                    panel(
                        section_title(
                            f"Practice score {vm.score:.2f}%", ft.Icons.FACT_CHECK_OUTLINED
                        ),
                        ft.ProgressBar(value=vm.score / 100),
                    ),
                    *[
                        panel(
                            ft.Text(item.question, weight=ft.FontWeight.W_600),
                            ft.Text(f"Correct answer: {item.options[item.correct_index]}"),
                            muted(item.explanation),
                        )
                        for item in result.questions
                    ],
                ]
            )
            if saving_allowed and not vm.saved:
                summary.controls.append(
                    actions(
                        button("Save as AI practice result", lambda: ctx.run(save), primary=True)
                    )
                )

    def grade() -> None:
        vm.grade(
            tuple(int(group.value) if group.value is not None else -1 for group in answer_groups)
        )
        render()

    def save() -> None:
        if vm.save_practice():
            ctx.notify("AI practice result saved in Assessments.")
            vm.load_topics()
        render()

    def load_saved() -> None:
        vm.open_saved()
        render()

    def change() -> None:
        vm.select(int(topic.value) if topic.value else None, task_values[tabs.selected_index])
        consent.value = False
        material.value = question.value = answer.value = ""
        practice.value = None
        if vm.task == AITask.FEEDBACK:
            practice.options = [
                ft.DropdownOption(str(index), item)
                for index, item in enumerate(vm.feedback_questions())
            ]
            if not practice.options and vm.error is None:
                vm.error = (
                    "Generate or open a practice quiz for this topic before requesting feedback."
                )
        render()

    async def generate(_: ft.ControlEvent) -> None:
        if vm.loading or vm.closed:
            return
        try:
            if vm.topic_id is None:
                raise ValidationError("Choose a topic first.")
            prompt_question = question.value or "" if vm.task == AITask.EXPLAIN else ""
            context = material.value or "" if material.visible else ""
            if vm.task == AITask.FEEDBACK and practice.value is not None and vm.last_quiz:
                item = vm.last_quiz.questions[int(practice.value)]
                prompt_question = item.question
                context = f"Expected answer: {item.options[item.correct_index]}. {item.explanation}"
            request = AIRequest(
                vm.topic_id,
                vm.task,
                material=context,
                question=prompt_question,
                answer=(answer.value or "") if vm.task == AITask.FEEDBACK else "",
                difficulty=difficulty.value or "Intermediate",
                question_count=whole_number(count.value, "question count")
                if vm.task == AITask.QUIZ
                else 3,
                consent=bool(consent.value),
            )
        except (ValidationError, ValueError) as error:
            vm.error = str(error)
            render()
            ctx.page.update()
            return
        for control in (topic, tabs, generate_button, saved_button):
            control.disabled = True
        progress.visible = True
        message.visible = False
        consent.value = False
        ctx.page.update()
        await vm.generate(request)
        if not vm.closed:
            ctx.page.update()

    generate_button = ft.Button(
        "Generate",
        icon=ft.Icons.AUTO_AWESOME,
        on_click=generate,
        bgcolor=ft.Colors.PRIMARY,
        color=ft.Colors.ON_PRIMARY,
        style=button_style(),
    )
    saved_button = button("Open saved response", lambda: ctx.run(load_saved))
    topic.on_select = lambda _: ctx.run(change)
    tabs.on_change = lambda _: ctx.run(change)
    vm.watch(render)
    render()
    return ft.Column(
        [
            heading("AI Study Assistant"),
            muted(
                "Practice retrieval, explain a topic, summarize material, or get answer feedback."
            ),
            panel(
                section_title("Target study topic", ft.Icons.SEARCH),
                topic,
                learning_context,
                *(
                    [muted("Add a study topic before using the assistant.")]
                    if not vm.topics
                    else []
                ),
            ),
            muted(
                "Gemini receives the selected topic title and your input when you give permission. "
                "Use fictional or non-sensitive material and verify generated answers. "
                "Practice scores are self-study results."
            ),
            panel(
                section_title("AI learning tasks", ft.Icons.AUTO_AWESOME_OUTLINED),
                tabs,
                material,
                question,
                practice,
                answer,
                difficulty,
                count,
                consent,
                actions(generate_button, saved_button),
                progress,
                message,
            ),
            status,
            questions,
            summary,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
