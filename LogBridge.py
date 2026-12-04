"""Bridge Python logging records into Qt signals."""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QObject, Signal


class LogEmitter(QObject):
    message = Signal(str)


class QtLogHandler(logging.Handler):
    def __init__(self, emitter: LogEmitter) -> None:
        super().__init__()
        self.emitter = emitter

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.emitter.message.emit(self.format(record))
        except Exception:  # noqa: BLE001
            self.handleError(record)


def setup_logging(emitter: LogEmitter, level: int = logging.INFO) -> None:
    formatter = logging.Formatter(
        "[%(levelname)1.1s %(asctime)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    handler = QtLogHandler(emitter)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(handler)

    ftp_logger = logging.getLogger("pyftpdlib")
    ftp_logger.setLevel(level)
    ftp_logger.addHandler(handler)
    ftp_logger.propagate = False

    if sys.stderr is not None:
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        root.addHandler(console)
