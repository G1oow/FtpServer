"""Tests for the thread-safe transfer monitor."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import TransferMonitor


class FakeSocket:
    def __init__(self, port: int) -> None:
        self._port = port

    def getsockname(self) -> tuple[str, int]:
        return "127.0.0.1", self._port


class FakeChannel:
    remote_ip = "192.168.1.20"
    socket = FakeSocket(2121)


class FakeHandler:
    def __init__(self, receive: bool, file_obj: Any, transmitted: int = 0) -> None:
        self.receive = receive
        self.file_obj = file_obj
        self.transmitted = transmitted
        self.transfer_finished = True
        self.socket = FakeSocket(50000)
        self.cmd_channel = FakeChannel()

    def get_transmitted_bytes(self) -> int:
        return self.transmitted


def test_upload_transfer_speed_completion_and_reset(tmp_path: Path) -> None:
    upload_path = tmp_path / "upload.bin"
    upload_path.write_bytes(b"data")
    handler = FakeHandler(True, upload_path.open("rb"))
    now = [0.0]
    monitor = TransferMonitor.TransferMonitor(clock=lambda: now[0])
    try:
        assert monitor.register_handler(handler) is True
        now[0] = 1.0
        handler.transmitted = 1000
        snapshot = monitor.snapshot()
        assert snapshot.active_count == 1
        assert snapshot.active[0].direction == TransferMonitor.UPLOAD
        assert snapshot.active[0].total_bytes is None
        assert snapshot.active[0].speed == 1000
        assert snapshot.total_uploaded == 1000

        now[0] = 2.0
        handler.transmitted = 3000
        snapshot = monitor.snapshot()
        assert snapshot.active[0].speed == 2000
        assert snapshot.peak_speed == 2000

        monitor.finish_handler(handler)
        snapshot = monitor.snapshot()
        assert snapshot.active_count == 0
        assert len(snapshot.completed) == 1
        record = snapshot.completed[0]
        assert record.size_bytes == 3000
        assert record.average_speed == 1500
        assert record.duration == 2.0
        assert snapshot.total_uploaded == 3000
        assert snapshot.total_downloaded == 0

        monitor.reset()
        empty = monitor.snapshot()
        assert empty.active_count == 0
        assert empty.completed == ()
        assert empty.total_uploaded == 0
        assert empty.total_downloaded == 0
    finally:
        handler.file_obj.close()


def test_download_total_and_directory_listing_ignored(tmp_path: Path) -> None:
    download_path = tmp_path / "download.bin"
    download_path.write_bytes(b"12345678")
    handler = FakeHandler(False, download_path.open("rb"), transmitted=4)
    monitor = TransferMonitor.TransferMonitor(clock=lambda: 1.0)
    try:
        assert monitor.register_handler(handler) is True
        snapshot = monitor.snapshot()
        assert snapshot.active[0].direction == TransferMonitor.DOWNLOAD
        assert snapshot.active[0].total_bytes == 8
        assert snapshot.active[0].transferred_bytes == 4

        monitor.finish_handler(handler)
        completed = monitor.snapshot().completed
        assert completed[0].direction == TransferMonitor.DOWNLOAD
        assert completed[0].size_bytes == 4
        assert monitor.snapshot().total_downloaded == 4
    finally:
        handler.file_obj.close()

    listing = FakeHandler(False, None)
    assert monitor.register_handler(listing) is False


def test_speed_test_file_detection() -> None:
    assert TransferMonitor.is_speed_test_file("FtpServer_SpeedTest_256MiB.bin")
    assert TransferMonitor.is_speed_test_file("C:/data/FtpServer_SpeedTest_64MiB_abc.bin")
    assert not TransferMonitor.is_speed_test_file("normal.bin")
