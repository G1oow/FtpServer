"""Dark real-time transfer dashboard for the Qt main window."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import Theme
from TransferMonitor import DOWNLOAD, MonitorSnapshot, TransferMonitor

CHART_SECONDS = 60.0
CHART_INTERVAL_MS = 500
CHART_MAX_POINTS = int(CHART_SECONDS * 1000 / CHART_INTERVAL_MS)


def format_bytes(value: float) -> str:
    """Format a byte count with binary units."""
    if value < 1024:
        return f"{int(value)} B"
    if value < 1024**2:
        return f"{value / 1024:.1f} KiB"
    if value < 1024**3:
        return f"{value / 1024**2:.2f} MiB"
    if value < 1024**4:
        return f"{value / 1024**3:.2f} GiB"
    return f"{value / 1024**4:.2f} TiB"


def format_speed(bytes_per_second: float) -> str:
    """Format a transfer speed with binary units per second."""
    if bytes_per_second < 1024:
        return f"{bytes_per_second:.0f} B/s"
    if bytes_per_second < 1024**2:
        return f"{bytes_per_second / 1024:.1f} KiB/s"
    if bytes_per_second < 1024**3:
        return f"{bytes_per_second / 1024**2:.2f} MiB/s"
    return f"{bytes_per_second / 1024**3:.2f} GiB/s"


def format_duration(seconds: float) -> str:
    """Format a duration compactly."""
    if seconds < 1:
        return f"{seconds * 1000:.0f} 毫秒"
    if seconds < 60:
        return f"{seconds:.1f} 秒"
    minutes = int(seconds // 60)
    rest = int(seconds % 60)
    return f"{minutes} 分 {rest} 秒"


class SpeedChart(QWidget):
    """A lightweight 60-second speed curve drawn with QPainter."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._samples: deque[float] = deque(maxlen=CHART_MAX_POINTS)
        self.setMinimumHeight(150)

    def sizeHint(self) -> QSize:
        return QSize(640, 170)

    def append_speed(self, speed: float) -> None:
        self._samples.append(max(0.0, speed))
        self.update()

    def reset(self) -> None:
        self._samples.clear()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Theme.SURFACE_INSET))
        painter.drawRoundedRect(rect, 12.0, 12.0)

        grid_pen = QPen(QColor(255, 255, 255, 16))
        grid_pen.setWidthF(1.0)
        painter.setPen(grid_pen)
        plot = rect.adjusted(10.0, 30.0, -10.0, -10.0)
        for index in range(1, 4):
            y = plot.top() + plot.height() * index / 4
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

        if len(self._samples) < 2:
            painter.setPen(QColor(255, 255, 255, 89))
            font = QFont(self.font())
            font.setPointSize(10)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "等待传输数据…")
            return

        maximum = max(1.0, max(self._samples))
        headroom = maximum * 1.15
        samples = list(self._samples)
        step = plot.width() / max(1, CHART_MAX_POINTS - 1)
        points = []
        for index, speed in enumerate(samples):
            x = plot.left() + index * step
            y = plot.bottom() - (speed / headroom) * plot.height()
            points.append((x, y))

        line_path = QPainterPath()
        line_path.moveTo(*points[0])
        for point in points[1:]:
            line_path.lineTo(*point)

        fill_path = QPainterPath(line_path)
        fill_path.lineTo(points[-1][0], plot.bottom())
        fill_path.lineTo(points[0][0], plot.bottom())
        fill_path.closeSubpath()

        gradient = QLinearGradient(0.0, plot.top(), 0.0, plot.bottom())
        gradient.setColorAt(0.0, QColor(99, 102, 241, 84))
        gradient.setColorAt(1.0, QColor(99, 102, 241, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawPath(fill_path)

        curve_pen = QPen(QColor(Theme.ACCENT_LINE))
        curve_pen.setWidthF(2.0)
        painter.setPen(curve_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(line_path)

        painter.setPen(QColor(Theme.ACCENT_SOFT))
        font = QFont(self.font())
        font.setPointSize(9)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(rect.left() + 10.0, rect.top() + 8.0, rect.width() - 20.0, 18.0),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            format_speed(samples[-1]),
        )


class TransferDashboard(QWidget):
    """Dashboard showing aggregate speed, active tasks and recent history."""

    summary_changed = Signal(int, float)

    def __init__(self, monitor: TransferMonitor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._monitor = monitor
        self._active_ids: list[int] = []
        self._build_ui()
        self._timer = QTimer(self)
        self._timer.setInterval(CHART_INTERVAL_MS)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    def _build_ui(self) -> None:
        self.setObjectName("transferDashboard")
        self.setStyleSheet(
            f"""
            QWidget#transferDashboard {{ background: transparent; }}
            QFrame#metricCard {{
                background: {Theme.SURFACE_RAISED};
                border: 1px solid {Theme.CARD_BORDER};
                border-top-color: {Theme.CARD_BORDER_TOP};
                border-radius: 16px;
            }}
            QLabel#metricTitle {{ color: {Theme.FG_45}; font-size: 12px; }}
            QLabel#metricValue {{ color: {Theme.FG}; font-size: 20px; font-weight: 600; }}
            QLabel#speedValue {{ color: {Theme.ACCENT_SOFT}; font-size: 30px; font-weight: 600; }}
            QLabel#sectionTitle {{ color: {Theme.FG_45}; font-size: 11px; font-weight: 600; }}
            QTableWidget {{
                background: rgba(255, 255, 255, 3);
                alternate-background-color: rgba(255, 255, 255, 6);
                color: {Theme.FG_80};
                border: 1px solid {Theme.HAIRLINE};
                border-radius: 12px;
            }}
            QHeaderView::section {{
                background: transparent;
                color: {Theme.FG_45};
                border: 0;
                border-bottom: 1px solid {Theme.HAIRLINE};
                padding: 6px 8px;
                font-size: 11px;
                font-weight: 600;
            }}
            QTableWidget::item {{ padding: 5px 8px; }}
            """
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        speed_card, self.speed_value = self._make_card("当前总速度", "speedValue")
        speed_card.setMinimumWidth(210)
        cards.addWidget(speed_card, 2)
        active_card, self.active_value = self._make_card("活动任务", "metricValue")
        cards.addWidget(active_card, 1)
        upload_card, self.upload_value = self._make_card("本次累计上传", "metricValue")
        cards.addWidget(upload_card, 1)
        download_card, self.download_value = self._make_card("本次累计下载", "metricValue")
        cards.addWidget(download_card, 1)
        peak_card, self.peak_value = self._make_card("本次采样峰值", "metricValue")
        cards.addWidget(peak_card, 1)
        layout.addLayout(cards)

        self.chart = SpeedChart(self)
        layout.addWidget(self.chart)

        layout.addWidget(self._section_title("活动任务"))
        self.active_table = QTableWidget(0, 7, self)
        self.active_table.setHorizontalHeaderLabels(
            ["方向", "文件", "进度", "已传输", "速度", "控制/数据端口", "客户端"]
        )
        self._configure_table(self.active_table)
        header = self.active_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.active_table, 3)

        layout.addWidget(self._section_title("最近完成（最多 5 条）"))
        self.completed_table = QTableWidget(0, 5, self)
        self.completed_table.setHorizontalHeaderLabels(["方向", "文件", "大小", "平均速度", "用时"])
        self._configure_table(self.completed_table)
        completed_header = self.completed_table.horizontalHeader()
        completed_header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        completed_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.completed_table, 2)

    def _make_card(self, title: str, value_object_name: str) -> tuple[QFrame, QLabel]:
        card = QFrame(self)
        card.setObjectName("metricCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 10, 14, 10)
        card_layout.setSpacing(2)
        title_label = QLabel(title, card)
        title_label.setObjectName("metricTitle")
        value_label = QLabel("—", card)
        value_label.setObjectName(value_object_name)
        value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card_layout.addWidget(title_label)
        card_layout.addWidget(value_label)
        return card, value_label

    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text, self)
        label.setObjectName("sectionTitle")
        return label

    def _configure_table(self, table: QTableWidget) -> None:
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)

    def reset_view(self) -> None:
        """Clear chart and tables when the server starts a new session."""
        self.chart.reset()
        self.active_table.setRowCount(0)
        self.completed_table.setRowCount(0)
        self._active_ids = []
        self.speed_value.setText("—")
        self.active_value.setText("0")
        self.upload_value.setText("0 B")
        self.download_value.setText("0 B")
        self.peak_value.setText("—")

    def refresh(self) -> None:
        """Read one snapshot from the monitor and update all widgets."""
        snapshot = self._monitor.snapshot()
        self._update_summary(snapshot)
        self._sync_active_table(snapshot)
        self._sync_completed_table(snapshot)
        self.summary_changed.emit(snapshot.active_count, snapshot.current_speed)

    def _update_summary(self, snapshot: MonitorSnapshot) -> None:
        self.speed_value.setText(format_speed(snapshot.current_speed))
        self.active_value.setText(str(snapshot.active_count))
        self.upload_value.setText(format_bytes(snapshot.total_uploaded))
        self.download_value.setText(format_bytes(snapshot.total_downloaded))
        self.peak_value.setText(format_speed(snapshot.peak_speed) if snapshot.peak_speed else "—")
        self.chart.append_speed(snapshot.current_speed)

    def _sync_active_table(self, snapshot: MonitorSnapshot) -> None:
        ids = [view.task_id for view in snapshot.active]
        if ids != self._active_ids:
            self._active_ids = ids
            self.active_table.setRowCount(len(snapshot.active))
            for row in range(len(snapshot.active)):
                for column in range(self.active_table.columnCount()):
                    item = QTableWidgetItem("")
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.active_table.setItem(row, column, item)
        for row, view in enumerate(snapshot.active):
            direction = "↓ 下载" if view.direction == DOWNLOAD else "↑ 上传"
            filename = f"⚡ {view.filename}" if view.is_speed_test else view.filename
            if view.total_bytes and view.total_bytes > 0:
                progress = f"{view.transferred_bytes * 100.0 / view.total_bytes:.1f}%"
                transferred = f"{format_bytes(view.transferred_bytes)} / {format_bytes(view.total_bytes)}"
            else:
                progress = "—"
                transferred = format_bytes(view.transferred_bytes)
            ports = (
                f"{view.control_port} / {view.data_port}"
                if view.control_port or view.data_port
                else "—"
            )
            values = [
                direction,
                filename,
                progress,
                transferred,
                format_speed(view.speed),
                ports,
                view.client,
            ]
            for column, value in enumerate(values):
                cell = self.active_table.item(row, column)
                if cell is not None:
                    cell.setText(value)
                    if column in (0, 2, 4):
                        cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

    def _sync_completed_table(self, snapshot: MonitorSnapshot) -> None:
        records = list(snapshot.completed)[:5]
        self.completed_table.setRowCount(len(records))
        for row, record in enumerate(records):
            direction = "↓ 下载" if record.direction == DOWNLOAD else "↑ 上传"
            filename = f"⚡ {record.filename}" if record.is_speed_test else record.filename
            if not record.completed:
                filename = f"{filename}（未完成）"
            values = [
                direction,
                filename,
                format_bytes(record.size_bytes),
                format_speed(record.average_speed),
                format_duration(record.duration),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column in (0, 2, 3, 4):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.completed_table.setItem(row, column, item)
