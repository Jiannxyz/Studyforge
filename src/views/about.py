"""About StudyForge and its capstone team."""

import flet as ft

from app_info import APP_NAME, VERSION
from views.ui import GAP, heading, muted, panel

TEAM = ("Jian Alvarez", "Christian Enzo Sta. Cruz", "Arvin Opiana", "Victoria Casey Alano")


def build_about_view() -> ft.Column:
    """Describe the application, release version, and project team."""
    return ft.Column(
        [
            heading("About"),
            panel(
                ft.Text(APP_NAME, theme_style=ft.TextThemeStyle.TITLE_LARGE),
                muted(f"Version {VERSION}"),
                ft.Text(
                    "A higher-education study planner for managing courses, recording progress, "
                    "and building explainable study plans from assessment results and deadlines."
                ),
                ft.Text("Project team", theme_style=ft.TextThemeStyle.TITLE_MEDIUM),
                ft.Text("\n".join(TEAM)),
                muted("CCCS 106 • CS 3110 • CS 319"),
            ),
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
