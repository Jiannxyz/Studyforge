"""About StudyForge and its capstone team."""

import flet as ft

from app_info import APP_NAME, VERSION
from views.ui import BRAND_SURFACE, GAP, brand, heading, muted, panel, section_title

TEAM = ("Jian Alvarez", "Christian Enzo Sta. Cruz", "Arvin Opiana", "Victoria Casey Alano")


def build_about_view(*, public: bool = False) -> ft.Column:
    """Describe the application, release version, and project team."""
    details = [
        muted(f"Version {VERSION}"),
        ft.Text(
            "A higher-education study planner for managing courses, recording progress, "
            "and building explainable study plans from assessment results and deadlines."
        ),
        section_title("Project team", ft.Icons.GROUP_OUTLINED),
        ft.Text("\n".join(TEAM)),
        muted("CCCS 106 • CS 3110 • CS 319"),
    ]
    if public:
        return ft.Column(
            [heading("About StudyForge"), *details],
            spacing=GAP,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
    return ft.Column(
        [
            heading("About"),
            panel(
                ft.Container(
                    ft.Row(
                        [
                            brand("crest", light_ink=True, size=42),
                            brand("wordmark", light_ink=True, size=16),
                        ],
                    ),
                    bgcolor=BRAND_SURFACE,
                    border_radius=12,
                    padding=12,
                    tooltip=APP_NAME,
                ),
                *details,
            ),
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
