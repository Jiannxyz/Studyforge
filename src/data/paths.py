"""Locate StudyForge's local database without opening it."""

import sys
from os import environ
from pathlib import Path
from uuid import UUID, uuid4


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


def recording_folder(*, fresh: bool) -> Path:
    """Start an empty Windows demo or reopen the latest take without touching normal data."""
    local_data = Path(environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    if not local_data.is_absolute():
        raise ValueError("The recording directory must be absolute.")
    root = local_data / "StudyForge-Demos"
    latest = root / "last-take.txt"
    if fresh:
        folder = root / uuid4().hex
        folder.mkdir(parents=True)
        marker = folder / "new-take.tmp"
        marker.write_text(folder.name, encoding="ascii")
        marker.replace(latest)
    else:
        # Only accept an ID, never a path supplied by a marker file.
        folder = root / UUID(hex=latest.read_text(encoding="ascii")).hex
        if not (folder / "studyforge.db").is_file():
            raise FileNotFoundError("The previous recording is unavailable.")
    return folder
