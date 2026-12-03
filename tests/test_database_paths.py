"""Tests for database location selection without opening SQLite."""

from pathlib import Path

import pytest

from data.paths import database_path


def test_flet_storage_directory_takes_precedence(monkeypatch, tmp_path):
    storage = tmp_path / "app storage"
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(storage))

    assert database_path() == storage / "studyforge.db"
    assert not storage.exists()


def test_windows_path_is_independent_of_working_directory(monkeypatch, tmp_path):
    local_data = tmp_path / "Local"
    monkeypatch.delenv("FLET_APP_STORAGE_DATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local_data))
    monkeypatch.setattr("data.paths.sys.platform", "win32")

    first_path = database_path()
    monkeypatch.chdir(tmp_path)

    assert first_path == database_path() == local_data / "StudyForge" / "studyforge.db"


def test_relative_flet_storage_is_rejected(monkeypatch):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(Path("relative") / "storage"))

    with pytest.raises(ValueError, match="absolute path"):
        database_path()
