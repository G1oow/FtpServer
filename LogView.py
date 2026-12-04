"""Dark, high-contrast Qt log panel with transfer highlighting."""

from __future__ import annotations

import html
import logging
import re

from PySide6.QtWidgets import QTextBrowser, QWidget

import Theme

LOG_BACKGROUND = Theme.SURFACE_INSET

# Qt's rich-text CSS does not honour rgba(), so the six alpha foreground
# tokens are pre-blended against the inset log background.
TIMESTAMP_COLOR = "#636363"
DEBUG_COLOR = "#636363"
INFO_COLOR = "#9F9F9F"
FILENAME_COLOR = "#FFFFFF"
TRANSFER_METRIC_COLOR = Theme.ACCENT_SOFT

LEVEL_COLORS: dict[int, str] = {
    logging.DEBUG: DEBUG_COLOR,
    logging.INFO: INFO_COLOR,
    logging.WARNING: Theme.WARNING,
    logging.ERROR: Theme.DANGER,
    logging.CRITICAL: "#EF4444",
}
MAX_LOG_BLOCKS = 1000

_TRANSFER_PATTERN = re.compile(
    r"(?P<action>下载|上传|追加上传|存储唯一文件)(?P<result>成功|失败)\s+"
    r"(?P<filename>.+?)\s+"
    r"(?P<size>\d+(?:\.\d+)?(?:Bytes|KiB|MiB|GiB))"
    r"(?:\s+(?P<duration>\S+)\s+(?P<speed>\S+))?$"
)


def _highlight_transfer(message: str) -> str:
    match = _TRANSFER_PATTERN.search(message)
    if match is None:
        return message
    result_color = Theme.SUCCESS if match.group("result") == "成功" else Theme.DANGER
    parts = [
        message[: match.start()],
        (
            f'<span style="color:{result_color};font-weight:700">{match.group("action")}'
            f'{match.group("result")}</span> '
        ),
        f'<span style="color:{FILENAME_COLOR};font-weight:700">{match.group("filename")}</span> ',
        f'<span style="color:{TRANSFER_METRIC_COLOR}">{match.group("size")}</span>',
    ]

    duration = match.group("duration")
    speed = match.group("speed")
    if duration:
        parts.append(f' <span style="color:{INFO_COLOR}">{duration}</span>')
    if speed:
        parts.append(
            f' <span style="color:{TRANSFER_METRIC_COLOR};font-weight:600">{speed}</span>'
        )
    parts.append(message[match.end() :])
    return "".join(parts)


def _highlight_auth(message: str) -> str:
    if "登录成功" in message:
        return message.replace(
            "登录成功",
            f'<span style="color:{Theme.SUCCESS};font-weight:700">登录成功</span>',
        )
    if "登录失败" in message:
        return message.replace(
            "登录失败",
            f'<span style="color:{Theme.DANGER};font-weight:700">登录失败</span>',
        )
    return message


def format_log_html(
    levelno: int,
    levelname: str,
    timestamp: str,
    message: str,
    category: str = "",
) -> str:
    """Render one log record as safe, colour-coded HTML."""
    color = LEVEL_COLORS.get(levelno, INFO_COLOR)
    escaped = html.escape(message).replace("\n", "<br/>")
    if category == "transfer":
        body = _highlight_transfer(escaped)
    elif category == "auth":
        body = _highlight_auth(escaped)
    else:
        body = escaped
    level_letter = (levelname or "INFO")[:1].upper()
    return (
        f'<div style="white-space:pre-wrap;">'
        f'<span style="color:{TIMESTAMP_COLOR};">[{level_letter} {html.escape(timestamp)}]</span> '
        f'<span style="color:{color};">{body}</span>'
        f"</div>"
    )


class LogView(QTextBrowser):
    """Read-only log viewer that follows the tail unless the user scrolls up."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setOpenExternalLinks(False)
        self.setPlaceholderText("暂无日志，开启服务后这里会显示关键事件与传输记录")
        self.document().setDefaultFont(Theme.mono_font(9.0))
        self.document().setMaximumBlockCount(MAX_LOG_BLOCKS)
        self.setStyleSheet(
            f"""
            QTextBrowser {{
                background: {LOG_BACKGROUND};
                color: {INFO_COLOR};
                border: 1px solid {Theme.HAIRLINE};
                border-radius: 12px;
                padding: 10px 12px;
                selection-background-color: {Theme.SELECTION};
                selection-color: {Theme.FG};
            }}
            """
        )

    def append_record(
        self,
        levelno: int,
        levelname: str,
        timestamp: str,
        message: str,
        category: str = "",
    ) -> None:
        """Append one structured record while preserving manual scrolling."""
        scroll_bar = self.verticalScrollBar()
        was_at_bottom = scroll_bar.value() >= scroll_bar.maximum() - 4
        self.append(format_log_html(levelno, levelname, timestamp, message, category))
        if was_at_bottom:
            scroll_bar.setValue(scroll_bar.maximum())
