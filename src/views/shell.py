"""Permission-aware desktop navigation and workspace presentation."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

import flet as ft

from services.academic_contracts import PreferencesView, Theme
from services.account_port import MAX_PROFILE_PICTURE_BYTES
from services.application_errors import ApplicationError, ValidationError
from viewmodels.profile import ProfileViewModel
from views.ui import (
    BRAND_SURFACE,
    COMPACT_WIDTH,
    DISPLAY,
    GAP,
    PADDING,
    QUICK_MOTION_MS,
    RADIUS,
    ScreenContext,
    actions,
    brand,
    dropdown,
    glass_backdrop,
    glass_border,
    muted,
    panel,
    section_title,
    show_form,
)
from workspace import AcademicWorkspace

_LEARNING_ROUTES = frozenset(
    {"dashboard", "courses", "topics", "assessments", "planner", "sessions", "ai"}
)
_TEAL_ACCENT = (ft.Colors.PRIMARY, ft.Colors.ON_PRIMARY, ft.Colors.PRIMARY_CONTAINER)
_BLUE_ACCENT = (ft.Colors.SECONDARY, ft.Colors.ON_SECONDARY, ft.Colors.SECONDARY_CONTAINER)
_VIOLET_ACCENT = (ft.Colors.TERTIARY, ft.Colors.ON_TERTIARY, ft.Colors.TERTIARY_CONTAINER)
_ROUTE_ACCENTS = {
    "courses": _BLUE_ACCENT,
    "topics": _VIOLET_ACCENT,
    "assessments": _BLUE_ACCENT,
    "ai": _VIOLET_ACCENT,
    "settings": _BLUE_ACCENT,
    "undo": _VIOLET_ACCENT,
    "accounts": _VIOLET_ACCENT,
    "advising": _BLUE_ACCENT,
    "audit": _BLUE_ACCENT,
}
_SIDEBAR_WIDTH = 216
_SIDEBAR_COLLAPSED_WIDTH = 74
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
        profile: ProfileViewModel,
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
        self._sidebar_collapsed = False
        self._wide_menu = ft.Column(
            spacing=6,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._compact_menu = dropdown("Navigate", ())
        self._compact_menu.on_select = self._select
        self._username = username
        self._settings = workspace.settings
        self._profile = profile
        self._profile.load_picture()
        self._picking_picture = False
        self._profile_avatars: list[ft.CircleAvatar] = []
        self._profile_menus: list[ft.PopupMenuButton] = []
        self._redraw_profile_picture: Callable[[], None] | None = None
        self._appearance_menus: list[ft.PopupMenuButton] = []
        self._drawer_header = ft.Container(
            ft.Column(
                [
                    section_title("Workspace"),
                    ft.Text(username, selectable=True),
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
        self._sidebar_wordmark = brand("wordmark", light_ink=True, size=12)
        self._sidebar_toggle = ft.IconButton(
            ft.Icons.CHEVRON_LEFT_ROUNDED,
            key="sidebar-toggle",
            tooltip="Collapse navigation",
            icon_color=ft.Colors.PRIMARY,
            bgcolor=ft.Colors.with_opacity(0.28, ft.Colors.SURFACE_BRIGHT),
            width=34,
            height=34,
            padding=0,
            on_click=self._toggle_sidebar,
        )
        self._sidebar_header = ft.Row(
            [
                ft.Container(
                    ft.Row(
                        [brand("crest", light_ink=True, size=25), self._sidebar_wordmark],
                        spacing=6,
                        tight=True,
                    ),
                    padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    bgcolor=BRAND_SURFACE,
                    border_radius=16,
                ),
                self._sidebar_toggle,
            ],
            spacing=7,
            run_spacing=7,
            wrap=True,
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self._desktop_navigation = ft.Container(
            ft.Column(
                [
                    self._sidebar_header,
                    self._wide_menu,
                ],
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            key="workspace-sidebar",
            width=_SIDEBAR_WIDTH,
            margin=ft.Margin.all(10),
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=[
                    ft.Colors.with_opacity(0.82, ft.Colors.SURFACE_CONTAINER_LOWEST),
                    ft.Colors.with_opacity(0.74, ft.Colors.PRIMARY_CONTAINER),
                    ft.Colors.with_opacity(0.60, ft.Colors.TERTIARY_CONTAINER),
                ],
                stops=[0.0, 0.52, 1.0],
            ),
            border=glass_border(),
            border_radius=22,
            padding=11,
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
        self._page_surface = ft.Container(self._viewport, expand=True)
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
                            self._page_surface,
                        ],
                        expand=True,
                        spacing=0,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                ],
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            bgcolor=ft.Colors.with_opacity(0.20, ft.Colors.SURFACE_CONTAINER_LOWEST),
            blur=ft.Blur(18, 18),
            border=glass_border(),
            border_radius=26,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )
        self._frame_inset = ft.Container(self._frame)
        self.control = glass_backdrop(self._frame_inset)
        self._unsubscribe = (
            workspace.state.subscribe(lambda _: self._refresh_view()),
            workspace.state.subscribe_undo_applied(lambda _: self._refresh_view()),
            workspace.state.subscribe_preferences(self._preferences_changed),
        )
        self._preferences_changed(self._settings.confirmed_preferences)
        self.resize()
        self.go(self._available()[0].key)
        if self._profile.load_error:
            self._notice.value = self._profile.load_error
            self._notice.color = ft.Colors.ERROR
            self._notice.visible = True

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
                    ft.Container(expand=True),
                    self._appearance_menu(compact=compact),
                    self._profile_menu(compact=compact),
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
            border=ft.Border(
                bottom=ft.BorderSide(1, ft.Colors.with_opacity(0.44, ft.Colors.OUTLINE))
            ),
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
            content=self._profile_avatar_content(),
            radius=15,
            color=ft.Colors.ON_PRIMARY,
            bgcolor=ft.Colors.PRIMARY,
        )
        self._profile_avatars.append(avatar)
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
                bgcolor=ft.Colors.with_opacity(0.58, ft.Colors.SURFACE_CONTAINER_LOWEST),
                border=glass_border(),
                border_radius=RADIUS,
                padding=ft.Padding.symmetric(horizontal=8, vertical=6),
            ),
            key="account-profile-compact" if compact else "account-profile",
            tooltip=f"Account menu for {self._username}",
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            menu_position=ft.PopupMenuPosition.UNDER,
        )
        self._profile_menus.append(menu)
        return menu

    def _profile_avatar_content(self, size: int = 30) -> ft.Control:
        initials = ft.Text(self._username[:2].upper(), size=size // 2, weight=ft.FontWeight.W_700)
        if self._profile.picture is None:
            return initials
        return ft.Image(
            self._profile.picture,
            width=size,
            height=size,
            cache_width=96,
            fit=ft.BoxFit.COVER,
            border_radius=size // 2,
            error_content=initials,
            semantics_label="Profile picture",
        )

    def profile_picture_panel(self) -> ft.Container:
        """Show the current picture and its account actions in Settings."""
        avatar = ft.CircleAvatar(
            key="settings-profile-avatar",
            radius=24,
            color=ft.Colors.ON_PRIMARY,
            bgcolor=ft.Colors.PRIMARY,
        )
        choose = ft.Button(icon=ft.Icons.IMAGE_OUTLINED, on_click=self._choose_profile_picture)
        remove = ft.TextButton(
            "Remove profile picture",
            icon=ft.Icons.DELETE_OUTLINE,
            on_click=lambda _: self.run(self._confirm_profile_picture_removal),
        )

        def redraw() -> None:
            avatar.content = self._profile_avatar_content(size=48)
            choose.content = (
                "Add profile picture" if self._profile.picture is None else "Change profile picture"
            )
            remove.disabled = not self._can_remove_picture()

        redraw()
        self._redraw_profile_picture = redraw
        return panel(
            section_title("Profile picture", ft.Icons.ACCOUNT_CIRCLE_OUTLINED),
            ft.Row([avatar, ft.Text(self._username, expand=True)], spacing=12),
            muted("PNG or JPEG, up to 2 MB."),
            actions(choose, remove),
        )

    def _can_remove_picture(self) -> bool:
        return self._profile.picture is not None or self._profile.load_error is not None

    async def _choose_profile_picture(self, _: ft.ControlEvent) -> None:
        if self._closed or self._picking_picture:
            return
        self._picking_picture = True
        try:
            files = await ft.FilePicker().pick_files(
                dialog_title="Choose a profile picture",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["png", "jpg", "jpeg"],
            )
        except (OSError, RuntimeError, ft.FletUnsupportedPlatformException):
            if not self._closed:
                self._notice.value = "The file picker could not be opened."
                self._notice.color = ft.Colors.ERROR
                self._notice.visible = True
                self.page.update()
            return
        finally:
            self._picking_picture = False
        if files:
            self.run(lambda: self._set_profile_picture(files[0]))

    def _set_profile_picture(self, selected: ft.FilePickerFile) -> None:
        if selected.path is None:
            raise ValidationError("Choose a local image in the desktop app.")
        if selected.size > MAX_PROFILE_PICTURE_BYTES:
            raise ValidationError("Choose a profile picture no larger than 2 MB.")
        try:
            with Path(selected.path).open("rb") as image_file:
                picture = image_file.read(MAX_PROFILE_PICTURE_BYTES + 1)
        except OSError as error:
            raise ValidationError("The selected image could not be opened.") from error
        self._profile.set_picture(picture)
        self._refresh_profile_picture()
        self.notify("Profile picture saved.")

    def _confirm_profile_picture_removal(self) -> None:
        def remove() -> None:
            self._profile.remove_picture()
            self._refresh_profile_picture()
            self.notify("Profile picture removed.")

        show_form(
            self,
            "Remove profile picture?",
            [muted("Your account will display your initials.")],
            remove,
            submit_label="Remove picture",
            destructive=True,
        )

    async def _open_menu(self, _: ft.ControlEvent) -> None:
        if not self._closed:
            await self.page.show_end_drawer()

    async def _drawer_select(self, event: ft.ControlEvent) -> None:
        routes = self._available()
        index = event.control.selected_index
        if self._closed or index is None or not 0 <= index < len(routes):
            return
        await self.page.close_end_drawer()
        self.run(lambda: self.go(routes[index].key, animate=True))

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
        animate: bool = False,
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
        animate = animate and destination is not self._active
        self._active = destination
        self._redraw = None
        self._redraw_profile_picture = None
        self._notice.visible = False
        _, _, tint = _ROUTE_ACCENTS.get(destination.key, _TEAL_ACCENT)
        self._page_surface.gradient = (
            None
            if destination.key == "dashboard"
            else ft.LinearGradient(
                begin=ft.Alignment.TOP_RIGHT,
                end=ft.Alignment.BOTTOM_LEFT,
                colors=[ft.Colors.with_opacity(0.84, tint), ft.Colors.with_opacity(0, tint)],
            )
        )
        screen = ft.Container(
            ft.Container(destination.build(self), width=1120),
            alignment=ft.Alignment.TOP_CENTER,
            padding=PADDING,
        )
        if animate:
            screen.opacity = 0.76
            screen.animate_opacity = ft.Animation(QUICK_MOTION_MS, ft.AnimationCurve.EASE_OUT)
            screen.on_size_change = self._reveal_screen
        self._viewport.controls = [screen]
        self._render_navigation()
        self._refresh_undo_notice()

    async def _reveal_screen(self, event: ft.LayoutSizeChangeEvent[ft.Container]) -> None:
        screen = event.control
        if screen is next(iter(self._viewport.controls), None) and screen.opacity != 1.0:
            screen.opacity = 1.0
            self.page.update()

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
        self._render_sidebar(available)
        self._render_profile_menus(available)

    def _render_sidebar(self, available: tuple[Route, ...]) -> None:
        self._wide_menu.controls = []
        self._add_navigation_group(
            "Learning", tuple(route for route in available if route.key in _LEARNING_ROUTES)
        )
        self._add_navigation_group(
            "Workspace", tuple(route for route in available if route.key not in _LEARNING_ROUTES)
        )

    def _refresh_profile_picture(self) -> None:
        for avatar in self._profile_avatars:
            avatar.content = self._profile_avatar_content()
        if self._redraw_profile_picture is not None:
            self._redraw_profile_picture()
        self._render_profile_menus(self._available())

    def _render_profile_menus(self, available: tuple[Route, ...]) -> None:
        for menu in self._profile_menus:
            menu.items = [
                ft.PopupMenuItem(
                    content=route.label,
                    icon=route.icon,
                    on_click=lambda _, key=route.key: self.run(lambda: self.go(key)),
                )
                for route in available
                if route.key in {"settings", "about"}
            ]
            menu.items.append(
                ft.PopupMenuItem(
                    content="Choose profile picture",
                    icon=ft.Icons.IMAGE_OUTLINED,
                    on_click=self._choose_profile_picture,
                )
            )
            if self._can_remove_picture():
                menu.items.append(
                    ft.PopupMenuItem(
                        content="Remove profile picture",
                        icon=ft.Icons.DELETE_OUTLINE,
                        on_click=lambda _: self.run(self._confirm_profile_picture_removal),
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
        if self._sidebar_collapsed:
            if self._wide_menu.controls:
                self._wide_menu.controls.append(
                    ft.Divider(height=12, color=ft.Colors.OUTLINE_VARIANT)
                )
        else:
            self._wide_menu.controls.append(
                ft.Container(
                    ft.Text(
                        title,
                        size=12,
                        weight=ft.FontWeight.W_700,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    padding=ft.Padding.only(left=10, top=6, bottom=2),
                )
            )
        self._wide_menu.controls.extend(self._sidebar_destination(route) for route in routes)

    def _sidebar_destination(self, route: Route) -> ft.Control:
        active = route is self._active
        accent, on_accent, tint = _ROUTE_ACCENTS.get(route.key, _TEAL_ACCENT)
        tooltip = f"{route.label} (current page)" if active else route.label
        style = ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=14),
            padding=ft.Padding.symmetric(horizontal=13, vertical=8),
            alignment=ft.Alignment.CENTER if self._sidebar_collapsed else ft.Alignment.CENTER_LEFT,
            color=on_accent if active else ft.Colors.ON_SURFACE,
            icon_color=on_accent if active else accent,
            bgcolor={
                ft.ControlState.DEFAULT: accent if active else ft.Colors.TRANSPARENT,
                ft.ControlState.HOVERED: accent
                if active
                else ft.Colors.with_opacity(0.28, ft.Colors.SURFACE_BRIGHT),
            },
            text_style=ft.TextStyle(font_family=DISPLAY, size=13, weight=ft.FontWeight.W_600),
            side={ft.ControlState.FOCUSED: ft.BorderSide(2, ft.Colors.OUTLINE)},
        )

        def select(_: ft.ControlEvent) -> None:
            self.run(lambda: self.go(route.key, animate=True))

        item: ft.IconButton | ft.TextButton
        if self._sidebar_collapsed:
            item = ft.IconButton(
                route.icon,
                key=f"sidebar-{route.key}",
                tooltip=tooltip,
                style=style,
                icon_size=19,
                width=44,
                height=40,
                padding=0,
                on_click=select,
            )
        else:
            item = ft.TextButton(
                route.label,
                key=f"sidebar-{route.key}",
                icon=route.icon,
                tooltip=tooltip,
                style=style,
                height=40,
                on_click=select,
            )
        return ft.Container(
            item,
            border_radius=14,
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=[
                    ft.Colors.with_opacity(0.40, ft.Colors.SURFACE_BRIGHT),
                    ft.Colors.with_opacity(0.55, tint),
                ],
            ),
        )

    def _toggle_sidebar(self, _: ft.ControlEvent) -> None:
        if self._closed:
            return
        self._sidebar_collapsed = not self._sidebar_collapsed
        collapsed = self._sidebar_collapsed
        self._desktop_navigation.width = _SIDEBAR_COLLAPSED_WIDTH if collapsed else _SIDEBAR_WIDTH
        self._sidebar_wordmark.visible = not collapsed
        self._sidebar_header.alignment = (
            ft.MainAxisAlignment.CENTER if collapsed else ft.MainAxisAlignment.SPACE_BETWEEN
        )
        self._sidebar_toggle.icon = (
            ft.Icons.CHEVRON_RIGHT_ROUNDED if collapsed else ft.Icons.CHEVRON_LEFT_ROUNDED
        )
        self._sidebar_toggle.tooltip = "Expand navigation" if collapsed else "Collapse navigation"
        self._wide_menu.horizontal_alignment = (
            ft.CrossAxisAlignment.CENTER if collapsed else ft.CrossAxisAlignment.STRETCH
        )
        self._render_sidebar(self._available())
        self.page.update()

    def _select(self, _: ft.ControlEvent) -> None:
        route = self._compact_menu.value
        if route:
            self.run(lambda: self.go(route, animate=True))

    def resize(self) -> None:
        """Switch navigation layout without rebuilding the active screen."""
        width = self.page.width
        narrow = isinstance(width, (int, float)) and width < COMPACT_WIDTH
        self._desktop_header.visible = not narrow
        self._desktop_navigation.visible = not narrow
        self._compact_navigation.visible = narrow
        self._frame_inset.padding = 0 if narrow else GAP
        self._frame.border_radius = 0 if narrow else 26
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
        self._redraw_profile_picture = None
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
