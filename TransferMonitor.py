"""Thread-safe transfer statistics and monitored data-channel handlers."""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mypyftpdlib.handlers.ftp.data import DTPHandler
from mypyftpdlib.handlers.ftps.data import TLS_DTPHandler

SPEED_TEST_PREFIX = "FtpServer_SpeedTest_"
DOWNLOAD = "download"
UPLOAD = "upload"
MAX_COMPLETED_TRANSFERS = 20
SAMPLE_INTERVAL_SECONDS = 0.5


def is_speed_test_file(filename: str) -> bool:
    """Return True when a transfer target looks like a generated speed-test file."""
    return os.path.basename(filename).startswith(SPEED_TEST_PREFIX)


@dataclass(frozen=True)
class TransferView:
    """Immutable snapshot of one active transfer."""

    task_id: int
    direction: str
    filename: str
    client: str
    control_port: int
    data_port: int
    transferred_bytes: int
    total_bytes: int | None
    elapsed: float
    speed: float
    peak_speed: float
    is_speed_test: bool
    completed: bool = False


@dataclass(frozen=True)
class CompletedTransfer:
    """One finished transfer record."""

    task_id: int
    direction: str
    filename: str
    client: str
    size_bytes: int
    average_speed: float
    duration: float
    completed: bool
    is_speed_test: bool


@dataclass(frozen=True)
class MonitorSnapshot:
    """Aggregated transfer state consumed by the GUI."""

    active: tuple[TransferView, ...]
    completed: tuple[CompletedTransfer, ...]
    total_uploaded: int
    total_downloaded: int
    current_speed: float
    peak_speed: float

    @property
    def active_count(self) -> int:
        return len(self.active)


@dataclass
class _ActiveTransfer:
    task_id: int
    handler: DTPHandler
    direction: str
    filename: str
    client: str
    control_port: int
    data_port: int
    total_bytes: int | None
    started_at: float
    last_sample_at: float
    last_bytes: int
    peak_speed: float = 0.0


def _socket_port(sock: Any) -> int:
    try:
        return int(sock.getsockname()[1])
    except (OSError, AttributeError, IndexError, TypeError):
        return 0


def _handler_file_name(handler: DTPHandler) -> str:
    file_obj = handler.file_obj
    if file_obj is None:
        return ""
    name = getattr(file_obj, "name", "")
    if isinstance(name, str) and name:
        return os.path.basename(name)
    return "未知文件"


def _download_total_bytes(handler: DTPHandler) -> int | None:
    file_obj = handler.file_obj
    if file_obj is None:
        return None
    try:
        stat = os.fstat(file_obj.fileno())
        position = int(file_obj.tell())
    except (OSError, AttributeError, ValueError, TypeError):
        return None
    return max(0, int(stat.st_size) - position)


class TransferMonitor:
    """Collect transfer statistics from DTP handlers in a thread-safe way."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.RLock()
        self._active: dict[int, _ActiveTransfer] = {}
        self._handler_tasks: dict[int, int] = {}
        self._completed: deque[CompletedTransfer] = deque(maxlen=MAX_COMPLETED_TRANSFERS)
        self._next_task_id = 1
        self._total_uploaded = 0
        self._total_downloaded = 0
        self._peak_speed = 0.0

    def reset(self) -> None:
        """Forget all statistics, for example when the server starts again."""
        with self._lock:
            self._active.clear()
            self._handler_tasks.clear()
            self._completed.clear()
            self._next_task_id = 1
            self._total_uploaded = 0
            self._total_downloaded = 0
            self._peak_speed = 0.0

    def register_handler(self, handler: DTPHandler) -> bool:
        """Register a data-channel handler; directory listings are ignored."""
        if handler.file_obj is None:
            return False
        with self._lock:
            handler_key = id(handler)
            if handler_key in self._handler_tasks:
                return True
            now = self._clock()
            direction = UPLOAD if handler.receive else DOWNLOAD
            task_id = self._next_task_id
            self._next_task_id += 1
            filename = _handler_file_name(handler)
            item = _ActiveTransfer(
                task_id=task_id,
                handler=handler,
                direction=direction,
                filename=filename,
                client=str(getattr(handler.cmd_channel, "remote_ip", "") or "未知"),
                control_port=_socket_port(getattr(handler.cmd_channel, "socket", None)),
                data_port=_socket_port(getattr(handler, "socket", None)),
                total_bytes=None if direction == UPLOAD else _download_total_bytes(handler),
                started_at=now,
                last_sample_at=now,
                last_bytes=0,
            )
            self._active[task_id] = item
            self._handler_tasks[handler_key] = task_id
            return True

    def finish_handler(self, handler: DTPHandler) -> None:
        """Archive a transfer when its data channel closes."""
        with self._lock:
            task_id = self._handler_tasks.pop(id(handler), None)
            if task_id is None:
                return
            item = self._active.pop(task_id, None)
            if item is None:
                return
            now = self._clock()
            transferred = max(0, int(handler.get_transmitted_bytes()))
            duration = max(0.0, now - item.started_at)
            sample_window = now - item.last_sample_at
            if sample_window > 0:
                final_speed = max(0.0, transferred - item.last_bytes) / sample_window
                item.peak_speed = max(item.peak_speed, final_speed)
            if transferred <= 0:
                return
            completed = bool(getattr(handler, "transfer_finished", False))
            average_speed = transferred / duration if duration > 0 else 0.0
            record = CompletedTransfer(
                task_id=task_id,
                direction=item.direction,
                filename=item.filename,
                client=item.client,
                size_bytes=transferred,
                average_speed=average_speed,
                duration=duration,
                completed=completed,
                is_speed_test=is_speed_test_file(item.filename),
            )
            self._completed.appendleft(record)
            if item.direction == UPLOAD:
                self._total_uploaded += transferred
            else:
                self._total_downloaded += transferred

    def snapshot(self) -> MonitorSnapshot:
        """Sample active handlers and return an immutable dashboard snapshot."""
        with self._lock:
            now = self._clock()
            views: list[TransferView] = []
            total_speed = 0.0
            active_uploaded = 0
            active_downloaded = 0
            for item in self._active.values():
                transferred = max(0, int(item.handler.get_transmitted_bytes()))
                sample_window = now - item.last_sample_at
                if sample_window > 0:
                    instant_speed = max(0, transferred - item.last_bytes) / sample_window
                    item.last_sample_at = now
                    item.last_bytes = transferred
                else:
                    instant_speed = 0.0
                item.peak_speed = max(item.peak_speed, instant_speed)
                if item.direction == UPLOAD:
                    active_uploaded += transferred
                else:
                    active_downloaded += transferred
                total_speed += instant_speed
                views.append(
                    TransferView(
                        task_id=item.task_id,
                        direction=item.direction,
                        filename=item.filename,
                        client=item.client,
                        control_port=item.control_port,
                        data_port=item.data_port,
                        transferred_bytes=transferred,
                        total_bytes=item.total_bytes,
                        elapsed=max(0.0, now - item.started_at),
                        speed=instant_speed,
                        peak_speed=item.peak_speed,
                        is_speed_test=is_speed_test_file(item.filename),
                    )
                )
            self._peak_speed = max(self._peak_speed, total_speed)
            return MonitorSnapshot(
                active=tuple(views),
                completed=tuple(self._completed),
                total_uploaded=self._total_uploaded + active_uploaded,
                total_downloaded=self._total_downloaded + active_downloaded,
                current_speed=total_speed,
                peak_speed=self._peak_speed,
            )


class MonitoredDTPHandler(DTPHandler):
    """DTP handler that reports its progress to a shared TransferMonitor."""

    monitor: TransferMonitor | None = None
    _monitor_registered = False

    def _register_monitor(self) -> None:
        if self.monitor is not None and not self._monitor_registered:
            self._monitor_registered = self.monitor.register_handler(self)

    def push_with_producer(self, producer: Any) -> None:
        self._register_monitor()
        super().push_with_producer(producer)

    def enable_receiving(self, type: str, cmd: str | None) -> None:
        super().enable_receiving(type, cmd)
        self._register_monitor()

    def close(self) -> None:
        try:
            super().close()
        finally:
            if self._monitor_registered:
                self._monitor_registered = False
                if self.monitor is not None:
                    self.monitor.finish_handler(self)


class MonitoredTLS_DTPHandler(MonitoredDTPHandler, TLS_DTPHandler):  # type: ignore[misc]
    """TLS variant of the monitored DTP handler."""
