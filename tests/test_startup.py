"""Headless checks for the desktop entry point."""

import tomllib
from pathlib import Path
from unittest.mock import Mock

import flet as ft

from app_info import APP_NAME, VERSION
from main import main


def test_startup_displays_project_version():
    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as project_file:
        project = tomllib.load(project_file)["project"]

    page = Mock(spec=ft.Page)
    main(page)

    assert VERSION == project["version"]
    assert page.title == APP_NAME
    page.add.assert_called_once()
    assert page.add.call_args.args[0].value == f"{APP_NAME} {VERSION}"
