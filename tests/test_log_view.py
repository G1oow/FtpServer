"""Tests for the structured log view and GUI log filtering."""

from __future__ import annotations

import logging

from PySide6.QtWidgets import QTextBrowser

import LogBridge
import LogView


def _record(name: str, level: int, category: str = "") -> logging.LogRecord:
    record = logging.LogRecord(name, level, __file__, 1, "message", (), None)
    if category:
        record.category = category
    return record


def test_gui_log_filter_keeps_ftpserver_and_important_pyftpdlib() -> None:
    assert LogBridge.should_emit_to_gui(_record("ftpserver", logging.INFO)) is True
    assert LogBridge.should_emit_to_gui(_record("pyftpdlib", logging.INFO)) is False
    assert (
        LogBridge.should_emit_to_gui(_record("pyftpdlib", logging.INFO, "transfer")) is True
    )
    assert LogBridge.should_emit_to_gui(_record("pyftpdlib", logging.INFO, "auth")) is True
    assert LogBridge.should_emit_to_gui(_record("pyftpdlib", logging.WARNING)) is True


def test_format_log_html_escapes_injection() -> None:
    rendered = LogView.format_log_html(
        logging.INFO,
        "INFO",
        "12:00:00",
        "<script>alert(1)</script>",
    )
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered


def test_format_log_html_highlights_transfer_details() -> None:
    rendered = LogView.format_log_html(
        logging.INFO,
        "INFO",
        "12:00:00",
        "127.0.0.1:2121-[alice] 下载成功 C:\\data\\movie.bin 10.00MiB 1.0秒 10.0MiB/s",
        "transfer",
    )
    assert "font-weight:700" in rendered
    assert "movie.bin" in rendered
    assert LogView.TRANSFER_METRIC_COLOR in rendered
    assert "10.0MiB/s" in rendered


def test_log_view_limits_blocks_and_accepts_records(qtbot) -> None:
    view = LogView.LogView()
    qtbot.addWidget(view)
    assert isinstance(view, QTextBrowser)
    assert view.document().maximumBlockCount() == LogView.MAX_LOG_BLOCKS
    view.append_record(logging.INFO, "INFO", "12:00:00", "测试日志", "")
    assert "测试日志" in view.toPlainText()
