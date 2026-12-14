"""Headless checks for the desktop entry point."""

import os
import sys
import tomllib
from pathlib import Path
from unittest.mock import Mock

import flet as ft

from app_info import APP_NAME, VERSION
from data.paths import database_path
from main import ASSETS, launch, main, production_main


def test_startup_displays_project_version():
    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as project_file:
        project = tomllib.load(project_file)["project"]

    page = Mock(spec=ft.Page)
    page.window = ft.Window()
    main(page)

    assert VERSION == project["version"]
    assert page.title == APP_NAME
    if sys.platform == "win32":
        assert page.window.icon == str(ASSETS / "brand" / "studyforge.ico")
        assert Path(page.window.icon).is_file()
    page.add.assert_called_once()
    assert page.add.call_args.args[0].value == f"{APP_NAME} {VERSION}"


def test_assets_resolve_from_the_application_even_if_launched_elsewhere(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    run = Mock()
    monkeypatch.setattr(ft, "run", run)
    launch([])
    run.assert_called_once_with(production_main, assets_dir=str(ASSETS))
    assert ASSETS.is_absolute()
    for file in ("brand/crest-white.svg", "brand/wordmark-white.svg", "fonts/inter.ttf"):
        assert (ASSETS / file).is_file()
    assert database_path() == tmp_path / "studyforge.db"


def test_recording_can_resume_or_start_fresh_without_replacing_existing_data(monkeypatch, tmp_path):
    from desktop_lifecycle import DesktopLifecycle, DesktopPhase
    from security.accounts import build_accounts

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("STUDYFORGE_AUDIT_KEY", raising=False)
    monkeypatch.delenv("STUDYFORGE_FIELD_KEY", raising=False)
    original = tmp_path / "StudyForge" / "studyforge.db"
    original.parent.mkdir()
    original.write_bytes(b"untouched")
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(original.parent))
    run = Mock()
    monkeypatch.setattr(ft, "run", run)

    launch(["--new-demo"])
    first = database_path()
    assert first.parent.parent == tmp_path / "StudyForge-Demos"
    assert DesktopLifecycle(build_accounts).start() is DesktopPhase.FIRST_RUN_SETUP
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(original.parent))
    launch(["--resume-demo"])
    assert database_path() == first
    launch(["--new-demo"])
    assert database_path() != first and first.is_file()
    assert DesktopLifecycle(build_accounts).start() is DesktopPhase.FIRST_RUN_SETUP
    assert original.read_bytes() == b"untouched"
    assert run.call_count == 3
    assert all(call.args == (production_main,) for call in run.call_args_list)


def test_resume_without_a_valid_demo_never_falls_back_to_regular_accounts(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("FLET_APP_STORAGE_DATA", raising=False)
    run = Mock()
    monkeypatch.setattr(ft, "run", run)
    root = tmp_path / "StudyForge-Demos"
    root.mkdir()
    for marker in ("../StudyForge", "0" * 32):
        (root / "last-take.txt").write_text(marker, encoding="ascii")
        launch(["--resume-demo"])
        assert run.call_args.args[0] is not production_main
        assert "FLET_APP_STORAGE_DATA" not in os.environ
    assert not (tmp_path / "StudyForge").exists()
