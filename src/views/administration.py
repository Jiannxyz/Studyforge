"""Account administration, adviser review, and read-only audit screens."""

from datetime import UTC, datetime

import flet as ft

from services.account_port import (
    AccountView,
    AuditEventView,
    AuditVerificationStatus,
    DesktopAccounts,
)
from services.application_errors import ApplicationError
from views.ui import (
    GAP,
    ScreenContext,
    actions,
    button,
    dropdown,
    feedback,
    heading,
    muted,
    panel,
    percent,
    secret_field,
    section_title,
    show_form,
    text_field,
)
from workspace import AcademicWorkspace

_ROLES = ("Student", "Academic Adviser", "Administrator", "Auditor")


def build_registration_policy_panel(ctx: ScreenContext, accounts: DesktopAccounts) -> ft.Container:
    """Read installation policy and request password confirmation before changing it."""
    confirmed: bool | None = None
    choice = ft.Switch(label="Allow Student self-registration")
    status = muted("")
    error = feedback()

    def load() -> None:
        nonlocal confirmed
        try:
            confirmed = accounts.student_registration_available()
            error.visible = False
        except ApplicationError as exc:
            confirmed = None
            error.value = str(exc)
            error.visible = True
        choice.value = confirmed
        choice.disabled = confirmed is None
        save_button.disabled = True
        if confirmed is None:
            status.value = "Registration policy is unavailable."
        elif confirmed:
            status.value = "Students can create their own accounts from sign-in."
        else:
            status.value = "Students must contact an administrator to obtain an account."

    def changed(_: ft.ControlEvent) -> None:
        save_button.disabled = confirmed is None or choice.value == confirmed
        ctx.page.update()

    def confirm_change() -> None:
        if confirmed is None or choice.value is None or choice.value == confirmed:
            return
        enabled = choice.value
        confirmation = secret_field("Your administrator password")

        def save() -> None:
            accounts.set_student_registration(enabled, confirmation=confirmation.value or "")
            load()
            ctx.notify("Registration policy saved.")

        show_form(
            ctx,
            "Enable Student registration" if enabled else "Disable Student registration",
            [muted("This policy applies to this StudyForge installation."), confirmation],
            save,
            secrets=(confirmation,),
        )

    save_button = button("Save registration policy", lambda: ctx.run(confirm_change), primary=True)
    choice.on_change = changed
    load()
    return panel(
        section_title("Student registration policy", ft.Icons.ADMIN_PANEL_SETTINGS_OUTLINED),
        choice,
        status,
        actions(save_button, button("Reload policy", lambda: ctx.run(load))),
        error,
    )


def build_administration_view(ctx: ScreenContext, accounts: DesktopAccounts) -> ft.Column:
    """Present account operations through the existing administrative service."""
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    search = text_field(label="Search by username")
    records: list[AccountView] = []
    error = feedback()
    assign = ctx.permits("role:assign")

    def reload() -> None:
        try:
            records[:] = accounts.list_accounts(search.value or "")
        except ApplicationError as exc:
            error.value = str(exc)
            error.visible = True
        else:
            error.value = ""
            error.visible = False
        render()

    def create() -> None:
        username = text_field(label="Username", max_length=64)
        name = text_field(label="Confidential display name", max_length=100)
        password = secret_field("New account password")
        confirmation = secret_field("Your administrator password")

        def save() -> str | None:
            accounts.create_account(
                username=username.value or "",
                display_name=name.value or "",
                password=password.value or "",
                confirmation=confirmation.value or "",
            )
            reload()
            ctx.notify("Account created. Assign a role to grant workspace access.")
            return None

        show_form(
            ctx,
            "Create account",
            [username, name, password, muted("Use at least 12 characters."), confirmation],
            save,
            submit_label="Create",
            secrets=(password, confirmation),
        )

    def profile(account: AccountView) -> None:
        current = accounts.get_account(account.user_id)
        name = text_field(label="New confidential display name", max_length=100)
        confirmation = secret_field("Your administrator password")

        def save() -> str | None:
            accounts.update_account(
                current.user_id,
                display_name=name.value or "",
                confirmation=confirmation.value or "",
            )
            reload()
            ctx.notify("Account profile updated.")
            return None

        show_form(
            ctx,
            current.username,
            [muted(f"Masked name: {current.display_name}"), name, confirmation],
            save,
            secrets=(confirmation,),
        )

    def reveal(account: AccountView) -> None:
        confirmation = secret_field("Your administrator password")
        value = ft.Text(visible=False, selectable=True)
        error = feedback()

        def clear() -> None:
            value.value = ""
            value.visible = False
            confirmation.value = ""

        def reveal_value() -> None:
            try:
                value.value = accounts.reveal_account_name(
                    account.user_id,
                    confirmation=confirmation.value or "",
                )
            except ApplicationError as exc:
                error.value = str(exc)
                error.visible = True
                return
            finally:
                confirmation.value = ""
            error.visible = False
            value.visible = True
            confirmation.visible = False
            confirm.visible = False

        def close() -> None:
            clear()
            ctx.page.pop_dialog()

        confirm = button("Reveal", lambda: ctx.run(reveal_value), primary=True)
        form = ft.AlertDialog(
            title=ft.Text("Reveal confidential display name"),
            content=ft.Column(
                [muted(account.username), confirmation, value, error],
                tight=True,
                width=360,
            ),
            scrollable=True,
            modal=True,
            inset_padding=ft.Padding.symmetric(horizontal=16, vertical=20),
            actions=[button("Close", close), confirm],
            on_dismiss=lambda _: clear(),
        )
        ctx.page.show_dialog(form)

    def activation(account: AccountView) -> None:
        active = not account.is_active
        label = "Activate" if active else "Deactivate"
        confirmation = secret_field("Your administrator password")

        def save() -> str | None:
            accounts.set_account_active(
                account.user_id, active, confirmation=confirmation.value or ""
            )
            reload()
            ctx.notify(f"{account.username} {'activated' if active else 'deactivated'}.")
            return None

        show_form(
            ctx,
            f"{label} {account.username}?",
            [confirmation],
            save,
            submit_label=label,
            destructive=not active,
            secrets=(confirmation,),
        )

    def reset_password(account: AccountView) -> None:
        new_password = secret_field("New account password")
        confirmation = secret_field("Your administrator password")

        def save() -> str | None:
            accounts.reset_password(
                account.user_id,
                new_password.value or "",
                confirmation=confirmation.value or "",
            )
            ctx.notify(f"Password reset for {account.username}.")
            return None

        show_form(
            ctx,
            f"Reset password for {account.username}",
            [new_password, muted("Use at least 12 characters."), confirmation],
            save,
            submit_label="Reset password",
            secrets=(new_password, confirmation),
        )

    def roles(account: AccountView) -> None:
        current = accounts.get_account(account.user_id)
        fields = [ft.Checkbox(label=role, value=role in current.roles) for role in _ROLES]
        confirmation = secret_field("Your administrator password")

        def save() -> str | None:
            selected = {role for role, field in zip(_ROLES, fields, strict=True) if field.value}
            accounts.assign_roles(account.user_id, selected, confirmation=confirmation.value or "")
            reload()
            ctx.notify(f"Roles updated for {account.username}.")
            return None

        show_form(
            ctx,
            f"Roles for {account.username}",
            [*fields, confirmation],
            save,
            submit_label="Save roles",
            secrets=(confirmation,),
        )

    def pair_adviser(*, remove: bool) -> None:
        active = [account for account in accounts.list_accounts() if account.is_active]
        adviser = dropdown(
            "Academic adviser",
            ((str(row.user_id), row.username) for row in active if "Academic Adviser" in row.roles),
        )
        learner = dropdown(
            "Student",
            ((str(row.user_id), row.username) for row in active if "Student" in row.roles),
        )
        confirmation = secret_field("Your administrator password")
        label = "Remove assignment" if remove else "Assign adviser"

        def save() -> str | None:
            if not adviser.value or not learner.value:
                return "Select an eligible adviser and student."
            action = accounts.unassign_adviser if remove else accounts.assign_adviser
            action(int(adviser.value), int(learner.value), confirmation=confirmation.value or "")
            ctx.notify("Adviser assignment removed." if remove else "Adviser assigned.")
            return None

        show_form(
            ctx,
            label,
            [adviser, learner, confirmation],
            save,
            submit_label=label,
            destructive=remove,
            secrets=(confirmation,),
        )

    def render() -> None:
        body.controls = []
        if not records and not error.visible:
            body.controls.append(muted("No accounts match this search."))
        for record in records:
            commands = [
                button("Edit profile", lambda row=record: ctx.run(lambda: profile(row))),
                button("Reveal name", lambda row=record: ctx.run(lambda: reveal(row))),
                button("Reset password", lambda row=record: ctx.run(lambda: reset_password(row))),
                button(
                    "Deactivate" if record.is_active else "Activate",
                    lambda row=record: ctx.run(lambda: activation(row)),
                    destructive=record.is_active,
                ),
            ]
            if assign:
                commands.append(button("Roles", lambda row=record: ctx.run(lambda: roles(row))))
            body.controls.append(
                panel(
                    ft.Text(record.username, weight=ft.FontWeight.W_600),
                    muted(
                        f"{record.display_name} · {'Active' if record.is_active else 'Inactive'}"
                    ),
                    muted(", ".join(record.roles) or "No roles assigned"),
                    actions(*commands),
                )
            )

    search.on_submit = lambda _: ctx.run(reload)
    reload()
    controls = [
        button("Search", lambda: ctx.run(reload), icon=ft.Icons.SEARCH),
        button("Create account", lambda: ctx.run(create), primary=True),
    ]
    if assign:
        controls.extend(
            [
                button("Assign adviser", lambda: ctx.run(lambda: pair_adviser(remove=False))),
                button("Remove assignment", lambda: ctx.run(lambda: pair_adviser(remove=True))),
            ]
        )
    return ft.Column(
        [
            heading("Account administration"),
            build_registration_policy_panel(ctx, accounts),
            panel(
                section_title("Account directory", ft.Icons.PEOPLE_OUTLINE),
                search,
                actions(*controls),
                error,
            ),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


def build_advising_view(ctx: ScreenContext, workspace: AcademicWorkspace) -> ft.Column:
    """Load progress and submissions for learners assigned to this adviser."""
    service = workspace.services.dashboard
    planner = workspace.services.planner
    learner = dropdown("Assigned learner", ())
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    error = feedback()

    def review(submission_id: int, decision: str) -> None:
        def confirm() -> str | None:
            planner.review_plan(submission_id, decision)
            render()
            ctx.notify("Review recorded.")
            return None

        label = "Accept plan" if decision == "accepted" else "Request changes"
        show_form(
            ctx,
            label,
            [ft.Text(f"Record this decision for plan #{submission_id}?")],
            confirm,
            submit_label=label,
        )

    def render() -> None:
        selected = learner.value
        if not selected:
            body.controls = [muted("No learners are currently assigned to this account.")]
            return
        try:
            summary = service.advising_summary(int(selected))
            submissions = planner.advising_submissions(int(selected))
        except ApplicationError as exc:
            body.controls = [feedback(str(exc))]
            return
        body.controls = [
            panel(
                section_title("Learning progress", ft.Icons.INSIGHTS),
                ft.Text(f"{summary.course_count} courses · {summary.topic_count} topics"),
                ft.Text(
                    f"{summary.assessed_topic_count} assessed · "
                    f"{summary.unassessed_topic_count} unassessed"
                ),
                ft.Text(f"Average mastery {percent(summary.average_mastery_percent)}"),
                ft.Text(
                    f"{summary.high_risk_topic_count} high risk · "
                    f"{summary.completed_study_minutes} min studied"
                ),
            )
        ]
        if not submissions:
            body.controls.append(muted("The learner has no submitted study plans."))
        for row in submissions:
            commands = []
            if row.decision is None and ctx.permits("study_plan:review"):
                commands = [
                    button(
                        "Accept plan",
                        lambda item=row: ctx.run(lambda: review(item.submission_id, "accepted")),
                    ),
                    button(
                        "Request changes",
                        lambda item=row: ctx.run(
                            lambda: review(item.submission_id, "changes_requested")
                        ),
                    ),
                ]
            body.controls.append(
                panel(
                    ft.Text(f"Plan #{row.submission_id} · {row.plan_date:%d %b %Y}"),
                    muted((row.decision or "Pending review").replace("_", " ").capitalize()),
                    *[
                        ft.Text(f"Session #{item.session_id} · {item.planned_minutes} min")
                        for item in row.allocations
                    ],
                    *([actions(*commands)] if commands else []),
                )
            )

    def load() -> None:
        try:
            assigned = service.list_assigned_learners()
        except ApplicationError as exc:
            learner.options = []
            learner.value = None
            body.controls = []
            error.value = str(exc)
            error.visible = True
            return
        choices = {str(row.learner_id): row.username for row in assigned}
        learner.options = [ft.DropdownOption(key, label) for key, label in choices.items()]
        if learner.value not in choices:
            learner.value = next(iter(choices), None)
        error.visible = False
        render()

    learner.on_select = lambda _: ctx.run(render)
    load()
    return ft.Column(
        [
            heading("Academic advising"),
            panel(
                section_title("Assigned learners", ft.Icons.GROUP_OUTLINED),
                learner,
                actions(button("Refresh", lambda: ctx.run(load), icon=ft.Icons.REFRESH)),
                error,
            ),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


def build_audit_view(ctx: ScreenContext, accounts: DesktopAccounts) -> ft.Column:
    """Filter authorized audit events and display the integrity check result."""
    rows: tuple[AuditEventView, ...] = ()
    query = text_field(label="Filter by action, actor ID, or resource")
    outcome = dropdown(
        "Outcome",
        (
            ("all", "All outcomes"),
            ("success", "Success"),
            ("denied", "Denied"),
            ("failure", "Failure"),
        ),
        value="all",
    )
    body = ft.Column(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    error = feedback()
    integrity = ft.Text(visible=False)
    offset = 0
    page_size = 20

    def move(delta: int) -> None:
        nonlocal offset
        offset = max(0, offset + delta)
        render()

    def filter_rows() -> None:
        nonlocal offset
        offset = 0
        render()

    def verify() -> None:
        try:
            report = accounts.verify_audit_detailed()
        except ApplicationError as exc:
            valid = False
            integrity.value = f"Audit verification failed. {exc}"
        else:
            valid = report.status is AuditVerificationStatus.VERIFIED
            integrity.value = report.message
        integrity.color = ft.Colors.PRIMARY if valid else ft.Colors.ERROR
        integrity.visible = True

    def render() -> None:
        search = (query.value or "").strip().casefold()
        selected = outcome.value
        filtered = [
            row
            for row in reversed(rows)
            if (
                selected in ("all", None, row.outcome)
                and search
                in (
                    f"{row.action} {row.actor_id or ''} "
                    f"{row.resource_type or ''} {row.resource_id or ''}"
                ).casefold()
            )
        ]
        batch = filtered[offset : offset + page_size]
        body.controls = [
            panel(
                ft.Text(f"#{row.event_id} · {row.action}", weight=ft.FontWeight.W_600),
                muted(
                    f"{datetime.fromtimestamp(row.occurred_at, UTC).astimezone():%d %b %Y %H:%M} · "
                    f"{row.outcome.capitalize()} · Actor {row.actor_id or 'system'}"
                ),
                *(
                    [ft.Text(f"{row.resource_type} #{row.resource_id or '—'}")]
                    if row.resource_type
                    else []
                ),
            )
            for row in batch
        ]
        if not batch and not error.visible:
            body.controls.append(muted("No audit records match these filters."))
        elif batch:
            previous = button("Previous", lambda: ctx.run(lambda: move(-page_size)))
            next_page = button("Next", lambda: ctx.run(lambda: move(page_size)))
            previous.disabled = offset == 0
            next_page.disabled = offset + page_size >= len(filtered)
            body.controls.append(
                actions(
                    previous,
                    ft.Text(f"{offset + 1}–{offset + len(batch)} of {len(filtered)}"),
                    next_page,
                )
            )

    def load() -> None:
        nonlocal rows
        try:
            rows = accounts.audit_entries()
        except ApplicationError as exc:
            error.value = str(exc)
            error.visible = True
        else:
            error.visible = False
        filter_rows()

    query.on_submit = lambda _: ctx.run(filter_rows)
    outcome.on_select = lambda _: ctx.run(filter_rows)
    load()
    return ft.Column(
        [
            heading("Audit records"),
            panel(
                section_title("Filter and verify audit records", ft.Icons.FACT_CHECK_OUTLINED),
                query,
                outcome,
                actions(
                    button("Filter", lambda: ctx.run(filter_rows)),
                    button("Reload", lambda: ctx.run(load)),
                    button("Verify integrity", lambda: ctx.run(verify), primary=True),
                ),
                integrity,
                error,
            ),
            body,
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
