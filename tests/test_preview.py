"""Check the preview entry point and its separation from the packaged app."""

import runpy
import tomllib
from pathlib import Path
from unittest.mock import Mock

import flet as ft


def test_preview_runs_outside_packaged_source():
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as config:
        app_root = root / tomllib.load(config)["tool"]["flet"]["app"]["path"]
    preview = root / "scripts" / "preview.py"
    assert not preview.is_relative_to(app_root)

    page = Mock(spec=ft.Page)
    runpy.run_path(str(preview))["main"](page)
    assert page.title == "StudyForge development preview"
    assert any("Graph traversal" in control.value for control in page.add.call_args.args)
