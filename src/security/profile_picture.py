"""Check the supported formats and resource limits for local profile pictures."""

from struct import unpack_from
from zlib import crc32

from services.account_port import MAX_PROFILE_PICTURE_BYTES
from services.application_errors import ValidationError

_MAX_EDGE = 4096
_PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
_JPEG_FRAMES = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def validate_profile_picture(picture: bytes) -> None:
    """Accept a bounded static PNG or JPEG for the desktop image decoder."""
    if not isinstance(picture, bytes):
        raise ValidationError("Choose a valid still PNG or JPEG image.")
    if len(picture) > MAX_PROFILE_PICTURE_BYTES:
        raise ValidationError("Choose a profile picture no larger than 2 MB.")
    if picture.startswith(_PNG_HEADER):
        size = _png_size(picture)
    elif picture.startswith(b"\xff\xd8") and picture.endswith(b"\xff\xd9"):
        size = _jpeg_size(picture)
    else:
        size = None
    if size is None:
        raise ValidationError("Choose a valid still PNG or JPEG image.")
    if not all(1 <= edge <= _MAX_EDGE for edge in size):
        raise ValidationError("Choose an image no larger than 4096 pixels on either side.")


def _png_size(picture: bytes) -> tuple[int, int] | None:
    """Check the PNG chunk envelope and reject animated images."""
    offset = 8
    has_image_data = False
    while offset + 12 <= len(picture):
        length, kind = unpack_from(">I4s", picture, offset)
        end = offset + 8 + length
        if end + 4 > len(picture) or kind == b"acTL":
            return None
        if crc32(picture[offset + 4 : end]) != unpack_from(">I", picture, end)[0]:
            return None
        if kind == b"IDAT" and length:
            has_image_data = True
        if kind == b"IEND":
            if has_image_data and length == 0 and end + 4 == len(picture):
                return unpack_from(">II", picture, 16)
            return None
        offset = end + 4
    return None


def _jpeg_size(picture: bytes) -> tuple[int, int] | None:
    """Read the frame dimensions before the first compressed scan."""
    offset = 2
    size = None
    while offset < len(picture) - 2 and picture[offset] == 0xFF:
        while offset < len(picture) and picture[offset] == 0xFF:
            offset += 1
        if offset + 3 > len(picture):
            return None
        marker, length = unpack_from(">BH", picture, offset)
        end = offset + 1 + length
        if length < 2 or end >= len(picture) - 2:
            return None
        if marker in _JPEG_FRAMES:
            if marker not in (0xC0, 0xC1, 0xC2) or size is not None or length < 8:
                return None
            size = unpack_from(">HH", picture, offset + 4)
        if marker == 0xDA:
            return size
        offset = end
    return None
