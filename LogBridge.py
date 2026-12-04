"""Bridge Python logging records into structured Qt signals."""

from __future__ import annotations

import logging
import sys
import time

from PySide6.QtCore import QObject, Signal

GUI_CATEGORIES = frozenset({"transfer", "auth"})


class LogEmitter(QObject):
    """Qt signal carrier for one formatted log record."""

    message = Signal(int, str, str, str, str)


def should_emit_to_gui(record: logging.LogRecord) -> bool:
    """Return True when a record is useful in the compact GUI log panel."""
    if record.name == "ftpserver" or record.name.startswith("ftpserver."):
        return True
    category = str(getattr(record, "category", ""))
    if record.name.startswith("pyftpdlib"):
        return record.levelno >= logging.WARNING or category in GUI_CATEGORIES
    return record.levelno >= logging.WARNING


class QtLogHandler(logging.Handler):
    def __init__(self, emitter: LogEmitter) -> None:
        super().__init__()
        self.emitter = emitter

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if not should_emit_to_gui(record):
                return
            message = record.getMessage()
            if record.exc_info:
                formatter = self.formatter if self.formatter is not None else logging.Formatter()
                trace = formatter.formatException(record.exc_info)
                message = f"{message}\n{trace}" if message else trace
            timestamp = time.strftime("%H:%M:%S", time.localtime(record.created))
            category = str(getattr(record, "category", ""))
            self.emitter.message.emit(
                record.levelno,
                record.levelname,
                timestamp,
                message,
                category,
            )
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
        ftp_logger.addHandler(console)
