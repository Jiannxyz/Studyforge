"""Locate StudyForge's local database without opening it."""

import sys
from os import environ
from pathlib import Path


def database_path() -> Path:
    """Return the database path in Flet storage or the platform's user-data folder."""
    if storage := environ.get("FLET_APP_STORAGE_DATA"):
        folder = Path(storage).expanduser()
        if not folder.is_absolute():
            raise ValueError("FLET_APP_STORAGE_DATA must be an absolute path")
    elif sys.platform == "win32":
        local_data = Path(environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        folder = local_data / "StudyForge"
    elif sys.platform == "darwin":
        folder = Path.home() / "Library" / "Application Support" / "StudyForge"
    else:
        user_data = Path(environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
        if not user_data.is_absolute():
            user_data = Path.home() / ".local" / "share"
        folder = user_data / "StudyForge"

    if not folder.is_absolute():
        raise ValueError("The user-data folder must be an absolute path")
    return folder / "studyforge.db"
