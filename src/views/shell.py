"""Permission-aware desktop navigation and workspace presentation."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from threading import Lock

import flet as ft

from app_info import APP_NAME, VERSION
from services.academic_contracts import PreferencesView
from services.ai_port import AITask
from services.application_errors import ApplicationError
from views.ui import (
    COMPACT_WIDTH,
    MONO,
    PADDING,
    QUICK_MOTION_MS,
    ScreenContext,
    is_dark,
    section_title,
)
from workspace import AcademicWorkspace

_LEARNING_ROUTES = frozenset(
    {"dashboard", "courses", "topics", "assessments", "planner", "sessions", "ai"}
)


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
        self.ai_task: AITask | None = None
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
        self._wide_menu = ft.Column(
            spacing=0,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._username = username
        self._profile_menus: dict[bool, ft.PopupMenuButton] = {}
        self._section_name = ft.AnimatedSwitcher(
            ft.Text(""),
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=QUICK_MOTION_MS,
            reverse_duration=QUICK_MOTION_MS,
        )
        self._toolbar_detail = ft.Text(
            color=ft.Colors.ON_SURFACE_VARIANT,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            size=12,
            expand=True,
        )
        self._toolbar_actions = ft.Row(spacing=6, tight=True)
        self._drawer_header = ft.Container(
            ft.Column(
                [
                    section_title("Navigation"),
                    ft.Text(username, selectable=True),
                    ft.TextButton("Sign out", icon=ft.Icons.LOGOUT, on_click=self._drawer_sign_out),
                ],
                spacing=8,
            ),
            padding=PADDING,
        )
        self._drawer = ft.NavigationDrawer(
            on_change=self._drawer_select,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            width=256,
            tile_padding=ft.Padding.symmetric(horizontal=8),
            indicator_color=ft.Colors.PRIMARY_CONTAINER,
            indicator_shape=ft.RoundedRectangleBorder(radius=4),
        )
        self.page.drawer = self._drawer
        self._desktop_header = self._desktop_toolbar()
        self._desktop_navigation = ft.Container(
            ft.Column(
                [self._sidebar_brand(), self._wide_menu, self._account_footer()],
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            key="workspace-sidebar",
            width=220,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            border=ft.Border(right=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )
        self._compact_navigation = self._mobile_toolbar()
        self._content_frame = ft.Container(
            alignment=ft.Alignment.TOP_CENTER,
            padding=14,
        )
        self._compact_heading = ft.Container(
            visible=False, padding=ft.Padding.only(left=14, right=14, top=14)
        )
        self._viewport = ft.Column(
            [self._compact_heading, self._content_frame],
            expand=True,
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.control = ft.Column(
            [
                self._compact_navigation,
                ft.Row(
                    [
                        self._desktop_navigation,
                        ft.Column(
                            [
                                self._desktop_header,
                                ft.Container(
                                    ft.Column([self._notice, self._busy, self._undo], spacing=4),
                                    padding=ft.Padding.symmetric(horizontal=PADDING),
                                ),
                                self._viewport,
                            ],
                            expand=True,
                            spacing=0,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        ),
                    ],
                    expand=True,
                    spacing=0,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
            ],
            expand=True,
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._unsubscribe = (
            workspace.state.subscribe(lambda _: self._refresh_view()),
            workspace.state.subscribe_undo_applied(lambda _: self._refresh_view()),
            workspace.state.subscribe_preferences(self._preferences_changed),
        )
        self._preferences_changed(workspace.settings.confirmed_preferences)
        self.resize()
        self.go(self._available()[0].key)

    def _brand(self, *, compact: bool = False) -> ft.Row:
        return ft.Row(
            [
                ft.Container(
                    ft.Image(
                        "brand/stitch-mark-mobile.svg" if compact else "brand/stitch-mark.svg",
                        width=16,
                        height=16,
                        exclude_from_semantics=True,
                    ),
                    bgcolor=ft.Colors.PRIMARY_CONTAINER,
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    border_radius=4,
                    alignment=ft.Alignment.CENTER,
                    width=28 if compact else 24,
                    height=28 if compact else 24,
                ),
                ft.Text(
                    "STUDY FORGE" if compact else APP_NAME,
                    weight=ft.FontWeight.W_700,
                    size=13,
                ),
            ],
            spacing=6,
            tight=True,
        )

    def _sidebar_brand(self) -> ft.Container:
        return ft.Container(
            ft.Row(
                [self._brand(), ft.Text(VERSION, font_family=MONO, size=11)],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            height=48,
            padding=ft.Padding.symmetric(horizontal=10),
            border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )

    def _account_footer(self) -> ft.Container:
        return ft.Container(
            ft.Row(
                [
                    self._profile_menu(compact=False),
                    ft.IconButton(
                        ft.Icons.LOGOUT,
                        tooltip="Sign out",
                        icon_size=17,
                        on_click=lambda _: self.close_session(),
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                spacing=4,
            ),
            padding=6,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )

    def _desktop_toolbar(self) -> ft.Container:
        return ft.Container(
            ft.Row(
                [
                    self._section_name,
                    self._toolbar_detail,
                    ft.IconButton(
                        ft.Icons.CONTRAST,
                        tooltip="Toggle light and dark theme",
                        icon_size=16,
                        on_click=lambda _: self.run(self._toggle_theme),
                    ),
                    self._toolbar_actions,
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.SURFACE,
            border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
            padding=ft.Padding.symmetric(horizontal=20),
            height=48,
        )

    def _mobile_toolbar(self) -> ft.Container:
        return ft.Container(
            ft.Row(
                [
                    ft.IconButton(
                        ft.Icons.MENU_ROUNDED,
                        tooltip="Open navigation menu",
                        on_click=self._open_menu,
                        icon_size=20,
                        width=36,
                        height=36,
                        bgcolor=ft.Colors.SURFACE_CONTAINER,
                    ),
                    self._brand(compact=True),
                    ft.Container(expand=True),
                    self._profile_menu(compact=True),
                ],
                spacing=6,
            ),
            height=56,
            padding=ft.Padding.symmetric(horizontal=14),
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )

    def _profile_menu(self, *, compact: bool) -> ft.PopupMenuButton:
        avatar = ft.CircleAvatar(
            content=ft.Text(self._username[:2].upper(), weight=ft.FontWeight.W_600, size=12),
            radius=15,
            color=ft.Colors.ON_PRIMARY_CONTAINER,
            bgcolor=ft.Colors.PRIMARY_CONTAINER,
        )
        summary = ft.Row(
            [avatar]
            if compact
            else [
                avatar,
                ft.Text(
                    self._username,
                    width=84,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    weight=ft.FontWeight.W_600,
                ),
                ft.Icon(ft.Icons.EXPAND_MORE_ROUNDED, size=18),
            ],
            spacing=8,
            tight=True,
        )
        menu = ft.PopupMenuButton(
            content=summary,
            key="account-profile-compact" if compact else "account-profile",
            tooltip=f"Account menu for {self._username}",
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            menu_position=ft.PopupMenuPosition.UNDER,
        )
        self._profile_menus[compact] = menu
        return menu

    async def _open_menu(self, _: ft.ControlEvent) -> None:
        if not self._closed:
            await self.page.show_drawer()

    async def _drawer_select(self, event: ft.ControlEvent) -> None:
        routes = self._available()
        index = event.control.selected_index
        if self._closed or index is None or not 0 <= index < len(routes):
            return
        await self.page.close_drawer()
        self.run(lambda: self.go(routes[index].key))

    async def _drawer_sign_out(self, _: ft.ControlEvent) -> None:
        await self.page.close_drawer()
        self.close_session()

    def permits(self, permission: str) -> bool:
        """Indicate whether the account should see an action."""
        return permission in self._permissions

    def _available(self) -> tuple[Route, ...]:
        return tuple(
            route
            for route in self._routes
            if route.permission is None or self.permits(route.permission)
        )

    def can_open(self, route: str) -> bool:
        """Check whether the current account can see the named destination."""
        return any(entry.key == route for entry in self._available())

    def go(
        self,
        route: str,
        *,
        course_id: int | None = None,
        topic_id: int | None = None,
        ai_task: AITask | None = None,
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
        self.ai_task = ai_task
        self._section_name.content = ft.Text(
            destination.label,
            key=destination.key,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            size=16,
            color=ft.Colors.ON_SURFACE,
            weight=ft.FontWeight.W_600,
        )
        self._redraw = None
        self._notice.visible = False
        self.set_toolbar("")
        self._content_frame.content = ft.Container(destination.build(self), width=1440)
        self._render_navigation()
        self._refresh_undo_notice()

    def _render_navigation(self) -> None:
        available = self._available()
        self._drawer.selected_index = available.index(self._active) if self._active else 0
        self._drawer.controls = [
            self._drawer_header,
            *[
                ft.NavigationDrawerDestination(label=route.label, icon=route.icon)
                for route in available
            ],
        ]
        self._wide_menu.controls = []
        self._add_navigation_group(
            "Learning", tuple(route for route in available if route.key in _LEARNING_ROUTES)
        )
        self._add_navigation_group(
            "Workspace", tuple(route for route in available if route.key not in _LEARNING_ROUTES)
        )
        for compact, menu in self._profile_menus.items():
            menu.items = [
                ft.PopupMenuItem(
                    content=route.label,
                    icon=route.icon,
                    on_click=lambda _, key=route.key: self.run(lambda: self.go(key)),
                )
                for route in available
                if route.key in {"settings", "about"}
            ]
            if compact:
                menu.items.append(
                    ft.PopupMenuItem(
                        content="Toggle theme",
                        icon=ft.Icons.CONTRAST,
                        on_click=lambda _: self.run(self._toggle_theme),
                    )
                )
                menu.items.append(
                    ft.PopupMenuItem(
                        content="Sign out",
                        icon=ft.Icons.LOGOUT,
                        on_click=lambda _: self.close_session(),
                    )
                )

    def _add_navigation_group(self, title: str, routes: tuple[Route, ...]) -> None:
        if not routes:
            return
        self._wide_menu.controls.append(
            ft.Container(
                ft.Text(
                    title, size=12, weight=ft.FontWeight.W_700, color=ft.Colors.ON_SURFACE_VARIANT
                ),
                padding=ft.Padding.only(left=12, top=10, bottom=2),
            )
        )
        self._wide_menu.controls.extend(
            ft.TextButton(
                route.label,
                icon=route.icon,
                tooltip=f"{route.label} (current page)" if route is self._active else route.label,
                height=26,
                margin=ft.Margin.symmetric(horizontal=6),
                style=ft.ButtonStyle(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                    shape=ft.RoundedRectangleBorder(radius=4),
                    text_style=ft.TextStyle(size=12, weight=ft.FontWeight.W_500),
                    side={ft.ControlState.FOCUSED: ft.BorderSide(2, ft.Colors.PRIMARY)},
                    animation_duration=100,
                    icon_size=15,
                    alignment=ft.Alignment.CENTER_LEFT,
                    color=ft.Colors.ON_SECONDARY_CONTAINER
                    if route is self._active
                    else ft.Colors.ON_SURFACE_VARIANT,
                    bgcolor=ft.Colors.SURFACE_CONTAINER if route is self._active else None,
                    icon_color=ft.Colors.PRIMARY
                    if route is self._active
                    else ft.Colors.ON_SURFACE_VARIANT,
                ),
                on_click=lambda _, key=route.key: self.run(lambda: self.go(key)),
            )
            for route in routes
        )

    def set_toolbar(
        self, detail: str, *commands: ft.Control, compact: ft.Control | None = None
    ) -> None:
        """Replace the desktop toolbar details and actions for the active page."""
        self._toolbar_detail.value = detail
        self._toolbar_actions.controls = list(commands)
        self._compact_heading.content = compact
        self._compact_heading.visible = self._compact_navigation.visible and compact is not None

    def _toggle_theme(self) -> None:
        self.page.theme_mode = ft.ThemeMode.LIGHT if is_dark(self.page) else ft.ThemeMode.DARK
        self._refresh_view()

    def resize(self) -> None:
        """Switch navigation layout without rebuilding the active screen."""
        width = self.page.width
        narrow = isinstance(width, (int, float)) and width < COMPACT_WIDTH
        self._desktop_header.visible = not narrow
        self._desktop_navigation.visible = not narrow
        self._compact_navigation.visible = narrow
        self._compact_heading.visible = narrow and self._compact_heading.content is not None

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
        if not self._closed and self._command_lock.acquire(blocking=False):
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
        self.page.drawer = None
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self._close_dialogs()

    def _close_dialogs(self) -> None:
        while isinstance(self.page.pop_dialog(), ft.DialogControl):
            pass
