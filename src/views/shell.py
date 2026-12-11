"""Permission-aware desktop navigation and workspace presentation."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from threading import Lock

import flet as ft

from services.academic_contracts import PreferencesView
from services.application_errors import ApplicationError
from views.ui import COMPACT_WIDTH, GAP, PADDING, ScreenContext, actions, button, dropdown, heading
from workspace import AcademicWorkspace


@dataclass(frozen=True)
class Route:
    """One desktop destination and its presentation permission."""

    key: str
    label: str
    icon: ft.IconData
    permission: str | None
    build: Callable[[ScreenContext], ft.Control]


class WorkspaceShell:
    """Keep account-specific view state and callbacks within one live workspace."""

    def __init__(
        self,
        page: ft.Page,
        workspace: AcademicWorkspace,
        routes: tuple[Route, ...],
        *,
        username: str,
        permissions: frozenset[str],
        read_permissions: Callable[[], frozenset[str]],
        session_error: Callable[[ApplicationError], bool],
        sign_out: Callable[[], None],
    ) -> None:
        self.page = page
        self.course_id: int | None = None
        self.topic_id: int | None = None
        self._routes = routes
        self._permissions = permissions
        self._read_permissions = read_permissions
        self._session_error = session_error
        self._sign_out = sign_out
        self._command_lock = Lock()
        self._active: Route | None = None
        self._redraw: Callable[[], None] | None = None
        self._closed = False
        self._monitor: Future[None] | None = None
        self._busy = ft.ProgressBar(visible=False)
        self._notice = ft.Text(visible=False, selectable=True)
        self._undo_state = workspace.undo
        self._undo = ft.TextButton(
            "Undo available",
            icon=ft.Icons.UNDO,
            visible=False,
            on_click=lambda _: self.run(lambda: self.go("undo")),
        )
        self._wide_menu = ft.Column(spacing=4, expand=True, scroll=ft.ScrollMode.AUTO)
        self._sidebar = ft.Container(
            content=ft.Column(
                [heading("Workspace"), self._wide_menu],
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            padding=PADDING,
            width=204,
        )
        self._compact_menu = dropdown("Navigate", ())
        self._compact_menu.on_select = self._select
        self._sign_out_control = button(
            "Sign out",
            self.close_session,
            icon=ft.Icons.LOGOUT,
        )
        self._viewport = ft.Column(
            expand=True,
            spacing=GAP,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.control = ft.Row(
            [
                self._sidebar,
                ft.Container(
                    ft.Column(
                        [
                            actions(
                                ft.Text(username, selectable=True),
                                self._sign_out_control,
                                self._undo,
                            ),
                            self._compact_menu,
                            self._notice,
                            self._busy,
                            self._viewport,
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        spacing=GAP,
                    ),
                    padding=PADDING,
                    expand=True,
                ),
            ],
            expand=True,
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._unsubscribe = (
            workspace.state.subscribe(lambda _: self._refresh_view()),
            workspace.state.subscribe_undo_applied(lambda _: self._refresh_view()),
            workspace.state.subscribe_preferences(self._preferences_changed),
        )
        self._preferences_changed(workspace.settings.confirmed_preferences)
        self.resize()
        self.go(self._available()[0].key)

    def permits(self, permission: str) -> bool:
        """Indicate whether the account should see an action."""
        return permission in self._permissions

    def _available(self) -> tuple[Route, ...]:
        return tuple(
            route
            for route in self._routes
            if route.permission is None or self.permits(route.permission)
        )

    def go(
        self,
        route: str,
        *,
        course_id: int | None = None,
        topic_id: int | None = None,
    ) -> None:
        """Navigate using only the current workspace and authorized route list."""
        destination = next((entry for entry in self._available() if entry.key == route), None)
        if self._closed or destination is None:
            return
        if course_id is not None:
            if course_id != self.course_id:
                self.topic_id = None
            self.course_id = course_id
        if topic_id is not None:
            self.topic_id = topic_id
        self._active = destination
        self._redraw = None
        self._notice.visible = False
        self._viewport.controls = [destination.build(self)]
        self._render_navigation()
        self._refresh_undo_notice()

    def _render_navigation(self) -> None:
        available = self._available()
        self._compact_menu.options = [
            ft.DropdownOption(route.key, route.label) for route in available
        ]
        self._compact_menu.value = self._active.key if self._active else None
        self._wide_menu.controls = [
            ft.TextButton(
                route.label,
                icon=route.icon,
                tooltip=route.label,
                style=ft.ButtonStyle(
                    alignment=ft.Alignment.CENTER_LEFT,
                    bgcolor=ft.Colors.SECONDARY_CONTAINER if route is self._active else None,
                    color=ft.Colors.ON_SECONDARY_CONTAINER if route is self._active else None,
                ),
                on_click=lambda _, key=route.key: self.run(lambda: self.go(key)),
            )
            for route in available
        ]

    def _select(self, _: ft.ControlEvent) -> None:
        route = self._compact_menu.value
        if route:
            self.run(lambda: self.go(route))

    def resize(self) -> None:
        """Switch navigation layout without rebuilding the active screen."""
        width = self.page.width
        narrow = isinstance(width, (int, float)) and width < COMPACT_WIDTH
        self._sidebar.visible = not narrow
        self._compact_menu.visible = narrow
        self._compact_menu.width = max(0, width - 2 * PADDING) if narrow else None

    def watch(self, render: Callable[[], None]) -> None:
        """Register the current screen's shared-state rendering callback."""
        self._redraw = render

    def _refresh_view(self) -> None:
        if not self._closed and self._redraw is not None:
            self._redraw()

    def _preferences_changed(self, preferences: PreferencesView) -> None:
        self.page.theme_mode = ft.ThemeMode(preferences.theme)
        self._refresh_view()

    def _refresh_undo_notice(self) -> None:
        self._undo.visible = (
            self.permits("undo:read") and self._undo_state.recent_undo_id is not None
        )

    def notify(self, message: str) -> None:
        """Show successful action feedback without opening a blocking overlay."""
        self._notice.value = message
        self._notice.color = ft.Colors.PRIMARY
        self._notice.visible = True

    def _refresh_permissions(self) -> bool:
        try:
            current = self._read_permissions()
        except ApplicationError as error:
            if not self._session_error(error):
                self._notice.value = str(error)
                self._notice.color = ft.Colors.ERROR
                self._notice.visible = True
            return False
        if current != self._permissions:
            self._permissions = current
            self._close_dialogs()
            allowed = self._available()
            destination = self._active if self._active in allowed else allowed[0]
            self.go(destination.key)
            return False
        return True

    def run(self, command: Callable[[], None]) -> None:
        """Serialize frontend commands and check the active session around each action."""
        if self._closed or not self._command_lock.acquire(blocking=False):
            return
        self._busy.visible = True
        try:
            self.page.update()
            if self._refresh_permissions():
                try:
                    command()
                except (ValueError, ApplicationError) as exc:
                    self._notice.value = str(exc)
                    self._notice.color = ft.Colors.ERROR
                    self._notice.visible = True
                if not self._closed:
                    self._refresh_permissions()
        finally:
            self._refresh_undo_notice()
            self._busy.visible = False
            self._command_lock.release()
            self.page.update()

    async def monitor_session(self) -> None:
        """Return expired sessions to sign-in even when the workspace is idle."""
        while not self._closed:
            await asyncio.sleep(30)
            if self._closed:
                break
            if self._command_lock.acquire(blocking=False):
                try:
                    if not self._refresh_permissions():
                        self.page.update()
                finally:
                    self._command_lock.release()

    def start_monitor(self) -> None:
        """Start the idle session check after the shell mounts."""
        self._monitor = self.page.run_task(self.monitor_session)

    def close_session(self) -> None:
        """Process an explicit sign-out without overlapping a mutation."""
        if self._command_lock.acquire(blocking=False):
            try:
                self._sign_out()
            finally:
                self._command_lock.release()

    def close(self) -> None:
        """Drop mounted callbacks, account-specific content, and visible dialogs."""
        self._closed = True
        if self._monitor is not None:
            self._monitor.cancel()
            self._monitor = None
        self._redraw = None
        self._routes = ()
        self._active = None
        self.course_id = self.topic_id = None
        self._notice.value = ""
        self._viewport.controls.clear()
        self._wide_menu.controls.clear()
        self._compact_menu.options = []
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self._close_dialogs()

    def _close_dialogs(self) -> None:
        while isinstance(self.page.pop_dialog(), ft.DialogControl):
            pass
