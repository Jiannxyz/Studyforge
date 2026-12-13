"""About StudyForge and its capstone team."""

import flet as ft

from app_info import APP_NAME, VERSION
from views.ui import BRAND_SURFACE, GAP, PADDING, RADIUS, brand, heading, panel

TEAM = (
    ("Jian F. Alvarez", "BackEnd, ML, and AI Integration"),
    ("Arvin Joshua V. Opiana", "Planner and account presentation"),
    ("Christian Enzo R. Sta. Cruz", "Frontend and UX"),
    ("Victoria Casey D. Alano", "Quality assurance and release"),
)


def build_about_view(*, public: bool = False) -> ft.Column:
    """Describe the application, release version, and project team."""
    details = [
        ft.Container(
            ft.Column(
                [
                    ft.Text(
                        f"Version {VERSION}",
                        theme_style=ft.TextThemeStyle.TITLE_LARGE,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        "StudyForge is an adaptive study planner for higher education. "
                        "It brings course, topic, and assessment records into one workspace "
                        "where students can track mastery and see which topics need attention. "
                        "The dashboard explains how assessment results and deadlines inform "
                        "study priorities."
                    ),
                    ft.Text(
                        "Students can build a study plan around their daily time budget, "
                        "track completed sessions, and review their progress. When configured, "
                        "the AI Study Assistant supports concept explanations, summaries, "
                        "practice quizzes, and feedback on answers."
                    ),
                ],
                width=660,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            alignment=ft.Alignment.TOP_CENTER,
        ),
        ft.Divider(height=1, color=ft.Colors.OUTLINE_VARIANT),
        ft.Container(
            ft.Column(
                [
                    ft.Text(
                        "Project team",
                        theme_style=ft.TextThemeStyle.TITLE_LARGE,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Column(
                        [
                            ft.Column(
                                [
                                    ft.Text(
                                        name,
                                        weight=ft.FontWeight.W_700,
                                        text_align=ft.TextAlign.CENTER,
                                    ),
                                    ft.Text(
                                        role,
                                        color=ft.Colors.ON_SURFACE_VARIANT,
                                        text_align=ft.TextAlign.CENTER,
                                    ),
                                ],
                                spacing=4,
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            )
                            for name, role in TEAM
                        ],
                        spacing=12,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Text(
                        "CCCS 106 • CS 3110 • CS 319",
                        color=ft.Colors.ON_SURFACE_VARIANT,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                width=660,
                spacing=PADDING,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            alignment=ft.Alignment.TOP_CENTER,
        ),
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
                    ft.Column(
                        [
                            brand("crest", light_ink=True, size=76),
                            brand("wordmark", light_ink=True, size=28),
                        ],
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        tight=True,
                    ),
                    alignment=ft.Alignment.CENTER,
                    bgcolor=BRAND_SURFACE,
                    border_radius=RADIUS,
                    padding=PADDING,
                    tooltip=APP_NAME,
                ),
                *details,
            ),
        ],
        spacing=GAP,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
