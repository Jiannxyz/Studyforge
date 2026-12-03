"""Run a development-only Flet preview with fictional study data."""

import flet as ft


def main(page: ft.Page) -> None:
    """Render a sample topic and study duration in the desktop client."""
    page.title = "StudyForge development preview"
    page.add(
        ft.Text("Sample study session"),
        ft.Text("Discrete Mathematics · Graph traversal"),
        ft.Text("Planned duration: 25 minutes"),
    )


if __name__ == "__main__":
    ft.run(main)
