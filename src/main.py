"""StudyForge desktop entry point."""

import flet as ft

from app_info import APP_NAME, VERSION


def main(page: ft.Page) -> None:
    """Display the project name and development version."""
    page.title = APP_NAME
    page.add(ft.Text(f"{APP_NAME} {VERSION}"))


if __name__ == "__main__":
    ft.run(main)
