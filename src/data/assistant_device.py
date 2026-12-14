"""Keep the team's assistant device identity outside the executable and backups."""

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from data.paths import database_path


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def _protect(raw: bytes, *, encrypt: bool) -> bytes:
    """Bind Windows credentials to the current user's profile with DPAPI."""
    if sys.platform != "win32":
        return raw
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    buffer = ctypes.create_string_buffer(raw)
    source = _Blob(len(raw), ctypes.addressof(buffer))
    result = _Blob()
    # CRYPTPROTECT_UI_FORBIDDEN, current user scope.
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError("Windows could not protect or open the device identity.")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def device_key() -> Ed25519PrivateKey:
    """Load one profile's signing identity, creating it only when absent."""
    # Classroom demo databases may move. The Windows device approval belongs to
    # this Windows profile across databases and different copies of the ZIP.
    if sys.platform == "win32":
        folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        if not folder.is_absolute():
            raise ValueError("Invalid Windows profile path")
        folder = folder / "StudyForge"
    else:
        folder = database_path().parent
    path = folder / ".studyforge-assistant-device"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        key = Ed25519PrivateKey.generate()
        wrapped = _protect(key.private_bytes_raw(), encrypt=True)
        try:
            with open(path, "xb", opener=_private_file) as stream:
                stream.write(wrapped)
            return key
        except FileExistsError:
            pass
    return Ed25519PrivateKey.from_private_bytes(_protect(path.read_bytes(), encrypt=False))


def _private_file(name: str, flags: int) -> int:
    """Use owner-only permissions on systems with POSIX access modes."""
    return os.open(name, flags, 0o600)
