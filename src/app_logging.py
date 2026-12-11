"""Local operational diagnostics for the desktop launcher."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler

from data.paths import database_path

logger = logging.getLogger("studyforge")


class _OperationalFileHandler(RotatingFileHandler):
    def handleError(self, record: logging.LogRecord) -> None:
        """Keep a failed disk write from emitting an internal logging traceback."""


@contextmanager
def desktop_log() -> Iterator[None]:
    """Record bounded operational diagnostics when the app data folder is writable."""
    try:
        path = database_path().with_name("studyforge.log")
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = _OperationalFileHandler(
            path, maxBytes=256 * 1024, backupCount=2, encoding="utf-8"
        )
    except (OSError, ValueError):
        logger.warning("StudyForge could not open its operational log.")
        yield
        return

    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    previous_level, previous_propagation = logger.level, logger.propagate
    logger.setLevel(logging.WARNING)
    logger.propagate = False
    logger.addHandler(handler)
    try:
        yield
    finally:
        logger.removeHandler(handler)
        handler.close()
        logger.setLevel(previous_level)
        logger.propagate = previous_propagation
