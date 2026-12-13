"""Permission-aware desktop navigation and workspace presentation."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from threading import Lock

import flet as ft

from services.academic_contracts import PreferencesView, Theme
from services.application_errors import ApplicationError
from views.ui import (
    BRAND_SURFACE,
    COMPACT_WIDTH,
    GAP,
    PADDING,
    QUICK_MOTION_MS,
    RADIUS,
    ScreenContext,
    brand,
    button,
    button_style,
    dropdown,
    section_title,
)
from workspace import AcademicWorkspace

_LEARNING_ROUTES = frozenset(
    {"dashboard", "courses", "topics", "assessments", "planner", "sessions", "ai"}
)
_APPEARANCE_CHOICES: tuple[tuple[Theme, str, ft.IconData], ...] = (
    ("light", "Light mode", ft.Icons.LIGHT_MODE_OUTLINED),
    ("dark", "Dark mode", ft.Icons.DARK_MODE_OUTLINED),
    ("system", "Use system appearance", ft.Icons.SETTINGS_BRIGHTNESS_OUTLINED),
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
            spacing=4,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._compact_menu = dropdown("Navigate", ())
        self._compact_menu.on_select = self._select
        self._username = username
        self._settings = workspace.settings
        self._profile_menus: dict[bool, ft.PopupMenuButton] = {}
        self._appearance_menus: list[ft.PopupMenuButton] = []
        self._section_name = ft.AnimatedSwitcher(
            ft.Text(""),
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=QUICK_MOTION_MS,
            reverse_duration=QUICK_MOTION_MS,
        )
        self._drawer_header = ft.Container(
            ft.Column(
                [
                    section_title("Workspace"),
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
            indicator_color=ft.Colors.SECONDARY_CONTAINER,
        )
        self.page.end_drawer = self._drawer
        self._desktop_header = self._header(compact=False)
        self._desktop_navigation = ft.Container(
            ft.Column(
                [
                    ft.Container(
                        ft.Row([self._brand_mark()]),
                        padding=ft.Padding.only(left=8, top=6, bottom=10),
                    ),
                    self._wide_menu,
                ],
                spacing=8,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            key="workspace-sidebar",
            width=210,
            bgcolor=ft.Colors.with_opacity(0.42, ft.Colors.SURFACE_CONTAINER_LOWEST),
            border=ft.Border(right=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
            padding=12,
        )
        self._compact_navigation = ft.Column(
            [
                self._header(compact=True),
                ft.Container(
                    self._compact_menu,
                    padding=ft.Padding.symmetric(horizontal=PADDING, vertical=10),
                ),
            ],
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._viewport = ft.Column(
            expand=True,
            spacing=GAP,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._frame = ft.Container(
            ft.Row(
                [
                    self._desktop_navigation,
                    ft.Column(
                        [
                            self._desktop_header,
                            self._compact_navigation,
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
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            bgcolor=ft.Colors.with_opacity(0.40, ft.Colors.SURFACE_CONTAINER_LOWEST),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=24,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            expand=True,
        )
        self.control = ft.Container(
            self._frame,
            gradient=ft.LinearGradient(
                begin=ft.Alignment.BOTTOM_LEFT,
                end=ft.Alignment.TOP_RIGHT,
                colors=[
                    ft.Colors.SURFACE,
                    ft.Colors.SURFACE_CONTAINER_HIGH,
                    ft.Colors.SURFACE_CONTAINER_HIGHEST,
                ],
            ),
            expand=True,
        )
        self._unsubscribe = (
            workspace.state.subscribe(lambda _: self._refresh_view()),
            workspace.state.subscribe_undo_applied(lambda _: self._refresh_view()),
            workspace.state.subscribe_preferences(self._preferences_changed),
        )
        self._preferences_changed(self._settings.confirmed_preferences)
        self.resize()
        self.go(self._available()[0].key)

    def _brand_mark(self) -> ft.Container:
        return ft.Container(
            ft.Row(
                [
                    brand("crest", light_ink=True, size=31),
                    brand("wordmark", light_ink=True, size=12),
                ],
                spacing=7,
                tight=True,
            ),
            padding=ft.Padding.symmetric(horizontal=9, vertical=6),
            bgcolor=BRAND_SURFACE,
            border_radius=RADIUS,
        )

    def _header(self, *, compact: bool) -> ft.Container:
        return ft.Container(
            ft.Row(
                [
                    *([self._brand_mark()] if compact else []),
                    ft.Container(
                        None if compact else self._section_name,
                        expand=True,
                    ),
                    self._appearance_menu(compact=compact),
                    self._profile_menu(compact=compact),
                    *(
                        [
                            button("Sign out", self.close_session, icon=ft.Icons.LOGOUT),
                        ]
                        if not compact
                        else []
                    ),
                    *(
                        [
                            ft.IconButton(
                                ft.Icons.MENU_ROUNDED,
                                tooltip="Open workspace navigation",
                                on_click=self._open_menu,
                            )
                        ]
                        if compact
                        else []
                    ),
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.with_opacity(0.40, ft.Colors.SURFACE_CONTAINER_LOWEST),
            border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
            padding=ft.Padding.symmetric(horizontal=PADDING, vertical=10),
        )

    def _appearance_menu(self, *, compact: bool) -> ft.PopupMenuButton:
        menu = ft.PopupMenuButton(
            icon=ft.Icons.CONTRAST,
            icon_color=ft.Colors.PRIMARY,
            tooltip="Appearance",
            key="appearance-compact" if compact else "appearance",
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            menu_position=ft.PopupMenuPosition.UNDER,
            items=[
                ft.PopupMenuItem(
                    content=label,
                    icon=icon,
                    data=mode,
                    on_click=lambda _, theme=mode: self.run(
                        lambda: self._settings.save_theme(theme)
                    ),
                )
                for mode, label, icon in _APPEARANCE_CHOICES
            ],
        )
        self._appearance_menus.append(menu)
        return menu

    def _profile_menu(self, *, compact: bool) -> ft.PopupMenuButton:
        avatar = ft.CircleAvatar(
            content=ft.Text(self._username[:2].upper(), weight=ft.FontWeight.W_700),
            radius=15,
            color=ft.Colors.ON_PRIMARY,
            bgcolor=ft.Colors.PRIMARY,
        )
        summary = ft.Row(
            [avatar]
            if compact
            else [
                avatar,
                ft.Text(
                    self._username,
                    width=108,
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
            content=ft.Container(
                summary,
                bgcolor=ft.Colors.SURFACE_CONTAINER,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                border_radius=RADIUS,
                padding=ft.Padding.symmetric(horizontal=8, vertical=6),
            ),
            key="account-profile-compact" if compact else "account-profile",
            tooltip=f"Account menu for {self._username}",
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            menu_position=ft.PopupMenuPosition.UNDER,
        )
        self._profile_menus[compact] = menu
        return menu

    async def _open_menu(self, _: ft.ControlEvent) -> None:
        if not self._closed:
            await self.page.show_end_drawer()

    async def _drawer_select(self, event: ft.ControlEvent) -> None:
        routes = self._available()
        index = event.control.selected_index
        if self._closed or index is None or not 0 <= index < len(routes):
            return
        await self.page.close_end_drawer()
        self.run(lambda: self.go(routes[index].key))

    async def _drawer_sign_out(self, _: ft.ControlEvent) -> None:
        await self.page.close_end_drawer()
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
        self._section_name.content = ft.Text(
            destination.label,
            key=destination.key,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            color=ft.Colors.ON_SURFACE_VARIANT,
            weight=ft.FontWeight.W_600,
        )
        self._redraw = None
        self._notice.visible = False
        self._viewport.controls = [
            ft.Container(
                ft.Container(destination.build(self), width=1120),
                alignment=ft.Alignment.TOP_CENTER,
                padding=PADDING,
            )
        ]
        self._render_navigation()
        self._refresh_undo_notice()

    def _render_navigation(self) -> None:
        available = self._available()
        for appearance_menu in self._appearance_menus:
            appearance_menu.visible = self.permits("preferences:write")
        self._drawer.selected_index = available.index(self._active) if self._active else 0
        self._drawer.controls = [
            self._drawer_header,
            *[
                ft.NavigationDrawerDestination(label=route.label, icon=route.icon)
                for route in available
            ],
        ]
        self._compact_menu.options = [
            ft.DropdownOption(route.key, route.label) for route in available
        ]
        self._compact_menu.value = self._active.key if self._active else None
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
                padding=ft.Padding.only(left=12, top=10, bottom=4),
            )
        )
        self._wide_menu.controls.extend(
            ft.TextButton(
                route.label,
                icon=route.icon,
                tooltip=f"{route.label} (current page)" if route is self._active else route.label,
                style=button_style(
                    alignment=ft.Alignment.CENTER_LEFT,
                    color=ft.Colors.ON_PRIMARY if route is self._active else ft.Colors.ON_SURFACE,
                    bgcolor=ft.Colors.PRIMARY if route is self._active else None,
                    icon_color=ft.Colors.ON_PRIMARY if route is self._active else ft.Colors.PRIMARY,
                ),
                on_click=lambda _, key=route.key: self.run(lambda: self.go(key)),
            )
            for route in routes
        )

    def _select(self, _: ft.ControlEvent) -> None:
        route = self._compact_menu.value
        if route:
            self.run(lambda: self.go(route))

    def resize(self) -> None:
        """Switch navigation layout without rebuilding the active screen."""
        width = self.page.width
        narrow = isinstance(width, (int, float)) and width < COMPACT_WIDTH
        self._desktop_header.visible = not narrow
        self._desktop_navigation.visible = not narrow
        self._compact_navigation.visible = narrow
        self.control.padding = 0 if narrow else GAP
        self._frame.border_radius = 0 if narrow else 24
        self._compact_menu.width = max(0, width - 2 * PADDING) if narrow else None

    def watch(self, render: Callable[[], None]) -> None:
        """Register the current screen's shared-state rendering callback."""
        self._redraw = render

    def _refresh_view(self) -> None:
        if not self._closed and self._redraw is not None:
            self._redraw()

    def _preferences_changed(self, preferences: PreferencesView) -> None:
        self.page.theme_mode = ft.ThemeMode(preferences.theme)
        for menu in self._appearance_menus:
            for item in menu.items:
                item.checked = item.data == preferences.theme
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
        self._compact_menu.options = []
        self.page.end_drawer = None
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self._close_dialogs()

    def _close_dialogs(self) -> None:
        while isinstance(self.page.pop_dialog(), ft.DialogControl):
            pass
