"""Tests for speed-test file helpers."""

from __future__ import annotations

import collections
import os
from pathlib import Path

import pytest

import SpeedTest


def test_speed_test_filename() -> None:
    assert SpeedTest.speed_test_filename(256) == "FtpServer_SpeedTest_256MiB.bin"
    assert SpeedTest.speed_test_filename(64) == "FtpServer_SpeedTest_64MiB.bin"
    with pytest.raises(ValueError):
        SpeedTest.speed_test_filename(0)


def test_create_and_delete_speed_test_file(tmp_path: Path) -> None:
    progress: list[int] = []
    path = SpeedTest.create_speed_test_file(str(tmp_path), 1, progress.append)
    try:
        assert os.path.basename(path) == "FtpServer_SpeedTest_1MiB.bin"
        assert os.path.getsize(path) == 1024 * 1024
        assert progress[-1] == 100
        assert SpeedTest.delete_speed_test_file(path) is True
        assert not os.path.exists(path)
        assert SpeedTest.delete_speed_test_file(path) is False
    finally:
        SpeedTest.delete_speed_test_file(path)


def test_check_disk_space_reports_shortage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    usage = collections.namedtuple("usage", ["total", "used", "free"])
    monkeypatch.setattr(SpeedTest.shutil, "disk_usage", lambda _directory: usage(0, 0, 1024))
    with pytest.raises(SpeedTest.SpeedTestError, match="磁盘剩余空间不足"):
        SpeedTest.check_disk_space(str(tmp_path), 1024 * 1024)


def test_build_speed_test_urls() -> None:
    urls = SpeedTest.build_speed_test_urls(
        ["ftp://192.168.1.5:2121", "ftp://[::1]:2121/"],
        "FtpServer_SpeedTest_256MiB.bin",
    )
    assert urls == [
        "ftp://192.168.1.5:2121/FtpServer_SpeedTest_256MiB.bin",
        "ftp://[::1]:2121/FtpServer_SpeedTest_256MiB.bin",
    ]
