"""Loopback and LAN speed-test helpers plus the Qt speed-test dialog."""

from __future__ import annotations

import ftplib
import os
import secrets
import shutil
import ssl
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import NetworkInfo
import ServerController
import Theme
from TransferDashboard import format_bytes, format_duration, format_speed
from TransferMonitor import SPEED_TEST_PREFIX

SPEED_TEST_SIZES_MIB: tuple[int, ...] = (64, 256, 512, 1024)
DEFAULT_SPEED_TEST_SIZE_MIB = 256
DISK_RESERVE_BYTES = 64 * 1024 * 1024
WRITE_CHUNK_SIZE = 1024 * 1024
TRANSFER_BLOCK_SIZE = 256 * 1024
SPEED_TEST_DIRECTION_DOWNLOAD = "download"
SPEED_TEST_DIRECTION_UPLOAD = "upload"


class SpeedTestError(RuntimeError):
    """Raised when a speed test cannot be prepared or executed."""


@dataclass(frozen=True)
class LoopbackResult:
    """Result of a loopback speed test."""

    direction: str
    size_bytes: int
    elapsed: float
    average_speed: float
    peak_speed: float


def speed_test_filename(size_mib: int) -> str:
    """Return the standard LAN speed-test filename for a size in MiB."""
    if size_mib <= 0:
        raise ValueError("测速文件大小必须大于 0")
    return f"{SPEED_TEST_PREFIX}{size_mib}MiB.bin"


def build_speed_test_urls(base_urls: list[str], filename: str) -> list[str]:
    """Append the generated filename to every FTP base URL."""
    suffix = "/" + quote(filename)
    return [url.rstrip("/") + suffix for url in base_urls]


def check_disk_space(directory: str, size_bytes: int, reserve_bytes: int = DISK_RESERVE_BYTES) -> None:
    """Raise SpeedTestError when generating the file would leave too little space."""
    try:
        free_bytes = shutil.disk_usage(directory).free
    except OSError as exc:
        raise SpeedTestError(f"无法读取磁盘剩余空间: {exc}") from exc
    required = size_bytes + reserve_bytes
    if free_bytes < required:
        raise SpeedTestError(
            f"磁盘剩余空间不足：需要 {format_bytes(required)}，"
            f"当前仅剩 {format_bytes(free_bytes)}"
        )


def _write_zero_file(
    path: str,
    size_bytes: int,
    progress_callback: Callable[[int], None] | None = None,
) -> None:
    chunk = b"\0" * WRITE_CHUNK_SIZE
    written = 0
    try:
        with open(path, "wb") as file:
            while written < size_bytes:
                amount = min(WRITE_CHUNK_SIZE, size_bytes - written)
                file.write(chunk[:amount])
                written += amount
                if progress_callback is not None:
                    progress_callback(min(100, int(written * 100 / size_bytes)))
        if written < size_bytes:
            raise SpeedTestError("测速文件写入不完整")
    except Exception:
        if os.path.exists(path):
            os.remove(path)
        raise


def create_speed_test_file(
    directory: str,
    size_mib: int,
    progress_callback: Callable[[int], None] | None = None,
) -> str:
    """Create a zero-filled LAN speed-test file and return its path."""
    if not os.path.isdir(directory):
        raise SpeedTestError(f"目录不存在: {directory}")
    filename = speed_test_filename(size_mib)
    path = os.path.join(directory, filename)
    size_bytes = size_mib * 1024 * 1024
    check_disk_space(directory, size_bytes)
    _write_zero_file(path, size_bytes, progress_callback)
    return path


def delete_speed_test_file(path: str) -> bool:
    """Delete a generated speed-test file; return True when it existed."""
    if not path or not os.path.exists(path):
        return False
    os.remove(path)
    return True


def _connect_speed_test_ftp(
    controller: ServerController.ServerController,
    session: ServerController.SpeedTestSession,
) -> tuple[ftplib.FTP, str, int]:
    host, port, tls_enabled = controller.speed_test_endpoint()
    if tls_enabled:
        context = ssl._create_unverified_context()
        ftp: ftplib.FTP = ftplib.FTP_TLS(context=context)
    else:
        ftp = ftplib.FTP()
    ftp.connect(host, port, timeout=30)
    ftp.login(session.username, session.password)
    if isinstance(ftp, ftplib.FTP_TLS):
        ftp.prot_p()
    ftp.set_pasv(True)
    return ftp, host, port


def run_loopback_transfer(
    controller: ServerController.ServerController,
    size_mib: int,
    direction: str,
    progress_callback: Callable[[int], None] | None = None,
) -> LoopbackResult:
    """Run a blocking loopback transfer over the real FTP/FTPS stack."""
    if direction not in (SPEED_TEST_DIRECTION_DOWNLOAD, SPEED_TEST_DIRECTION_UPLOAD):
        raise ValueError("未知的测速方向")
    size_bytes = size_mib * 1024 * 1024
    session: ServerController.SpeedTestSession | None = None
    local_dir = tempfile.mkdtemp(prefix="ftpserver_speedtest_")
    filename = f"{SPEED_TEST_PREFIX}{size_mib}MiB_{secrets.token_hex(3)}.bin"
    local_path = os.path.join(local_dir, filename)
    server_path = os.path.join(
        controller.settings.directoryList[0] if controller.settings.directoryList else local_dir,
        filename,
    )
    ftp: ftplib.FTP | None = None
    try:
        session = controller.create_speed_test_session()
        server_path = os.path.join(session.root, filename)
        if direction == SPEED_TEST_DIRECTION_UPLOAD:
            _write_zero_file(local_path, size_bytes)
        else:
            _write_zero_file(server_path, size_bytes)
        ftp, _host, _port = _connect_speed_test_ftp(controller, session)

        transferred = 0
        peak_speed = 0.0
        last_sample_at = time.monotonic()
        last_sample_bytes = 0
        started_at = last_sample_at

        def on_block(block: bytes) -> None:
            nonlocal transferred, peak_speed, last_sample_at, last_sample_bytes
            transferred += len(block)
            now = time.monotonic()
            window = now - last_sample_at
            if window >= 0.2:
                instant_speed = (transferred - last_sample_bytes) / window
                peak_speed = max(peak_speed, instant_speed)
                last_sample_at = now
                last_sample_bytes = transferred
            if progress_callback is not None:
                progress_callback(min(99, int(transferred * 100 / size_bytes)))

        if direction == SPEED_TEST_DIRECTION_DOWNLOAD:
            ftp.retrbinary(f"RETR {filename}", on_block, blocksize=TRANSFER_BLOCK_SIZE)
        else:
            with open(local_path, "rb") as source:
                ftp.storbinary(
                    f"STOR {filename}",
                    source,
                    blocksize=TRANSFER_BLOCK_SIZE,
                    callback=on_block,
                )
        elapsed = max(time.monotonic() - started_at, 1e-9)
        average_speed = size_bytes / elapsed
        peak_speed = max(peak_speed, average_speed)
        if progress_callback is not None:
            progress_callback(100)
        return LoopbackResult(
            direction=direction,
            size_bytes=size_bytes,
            elapsed=elapsed,
            average_speed=average_speed,
            peak_speed=peak_speed,
        )
    finally:
        if ftp is not None:
            try:
                ftp.quit()
            except (OSError, EOFError, ftplib.Error):
                ftp.close()
        if os.path.exists(server_path):
            os.remove(server_path)
        shutil.rmtree(local_dir, ignore_errors=True)
        if session is not None:
            controller.release_speed_test_session(session)


class SpeedTestWorker(QThread):
    """Background worker for a loopback transfer."""

    progress = Signal(int)
    result_ready = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        controller: ServerController.ServerController,
        size_mib: int,
        direction: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self._size_mib = size_mib
        self._direction = direction

    def run(self) -> None:
        try:
            result = run_loopback_transfer(
                self._controller,
                self._size_mib,
                self._direction,
                self.progress.emit,
            )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
        else:
            self.result_ready.emit(result)


class SpeedTestFileWorker(QThread):
    """Background worker that creates a large LAN speed-test file."""

    progress = Signal(int)
    created = Signal(str)
    failed = Signal(str)

    def __init__(self, directory: str, size_mib: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._directory = directory
        self._size_mib = size_mib

    def run(self) -> None:
        try:
            path = create_speed_test_file(
                self._directory,
                self._size_mib,
                self.progress.emit,
            )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
        else:
            self.created.emit(path)


class SpeedTestDialog(QDialog):
    """Dialog offering loopback self-test and LAN speed-test file modes."""

    def __init__(
        self,
        controller: ServerController.ServerController,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self._loop_worker: SpeedTestWorker | None = None
        self._file_worker: SpeedTestFileWorker | None = None
        self._generated_path: str | None = None
        self._busy = False
        self.setWindowTitle("测速")
        self.setMinimumWidth(620)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        if not self._controller.is_running():
            notice = QLabel("服务未运行，请先在“服务控制”标签页开启服务后再测速。", self)
            notice.setStyleSheet(f"color: {Theme.WARNING}; font-weight: 600;")
            notice.setWordWrap(True)
            layout.addWidget(notice)
        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_loopback_tab(), "本机回环自测")
        self.tabs.addTab(self._build_lan_tab(), "局域网实测")
        self.tabs.setEnabled(self._controller.is_running())
        layout.addWidget(self.tabs, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.close_button = QPushButton("关闭", self)
        self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

    def _build_loopback_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        hint = QLabel(
            "通过完整的 FTP/FTPS 服务栈在本机传输测试数据，用于评估服务端处理上限。\n"
            "注意：回环测试不经过网卡，结果不代表真实内网带宽。",
            tab,
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {Theme.WARNING};")
        layout.addWidget(hint)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("文件大小", tab))
        self.loop_size_combo = QComboBox(tab)
        for size_mib in SPEED_TEST_SIZES_MIB:
            self.loop_size_combo.addItem(f"{size_mib} MiB", size_mib)
        self.loop_size_combo.setCurrentIndex(
            SPEED_TEST_SIZES_MIB.index(DEFAULT_SPEED_TEST_SIZE_MIB)
        )
        controls.addWidget(self.loop_size_combo)
        controls.addWidget(QLabel("方向", tab))
        self.loop_direction_combo = QComboBox(tab)
        self.loop_direction_combo.addItem("下载（服务器 → 本机）", SPEED_TEST_DIRECTION_DOWNLOAD)
        self.loop_direction_combo.addItem("上传（本机 → 服务器）", SPEED_TEST_DIRECTION_UPLOAD)
        controls.addWidget(self.loop_direction_combo, 1)
        self.loop_start_button = QPushButton("开始回环自测", tab)
        self.loop_start_button.clicked.connect(self._start_loopback)
        controls.addWidget(self.loop_start_button)
        layout.addLayout(controls)

        self.loop_progress = QProgressBar(tab)
        self.loop_progress.setRange(0, 100)
        self.loop_progress.setValue(0)
        layout.addWidget(self.loop_progress)

        self.loop_result_label = QLabel("尚未运行测速。", tab)
        self.loop_result_label.setWordWrap(True)
        self.loop_result_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self.loop_result_label)
        layout.addStretch(1)
        return tab

    def _build_lan_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        hint = QLabel(
            "在当前服务器根目录生成测速文件，用手机或另一台电脑通过下列地址下载。\n"
            "仪表盘会记录真实内网速度；这是获取局域网带宽峰值的可靠方式。",
            tab,
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {Theme.FG_45};")
        layout.addWidget(hint)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("文件大小", tab))
        self.lan_size_combo = QComboBox(tab)
        for size_mib in SPEED_TEST_SIZES_MIB:
            self.lan_size_combo.addItem(f"{size_mib} MiB", size_mib)
        self.lan_size_combo.setCurrentIndex(
            SPEED_TEST_SIZES_MIB.index(DEFAULT_SPEED_TEST_SIZE_MIB)
        )
        controls.addWidget(self.lan_size_combo)
        self.lan_generate_button = QPushButton("生成测速文件", tab)
        self.lan_generate_button.clicked.connect(self._start_lan_file)
        controls.addWidget(self.lan_generate_button)
        self.lan_delete_button = QPushButton("删除测速文件", tab)
        self.lan_delete_button.clicked.connect(self._delete_lan_file)
        self.lan_delete_button.setEnabled(False)
        controls.addWidget(self.lan_delete_button)
        controls.addStretch(1)
        layout.addLayout(controls)

        self.lan_progress = QProgressBar(tab)
        self.lan_progress.setRange(0, 100)
        self.lan_progress.setValue(0)
        layout.addWidget(self.lan_progress)

        self.lan_status_label = QLabel("尚未生成测速文件。", tab)
        self.lan_status_label.setWordWrap(True)
        layout.addWidget(self.lan_status_label)

        self.lan_url_list = QListWidget(tab)
        self.lan_url_list.setMinimumHeight(130)
        layout.addWidget(self.lan_url_list, 1)
        copy_row = QHBoxLayout()
        copy_row.addStretch(1)
        self.copy_urls_button = QPushButton("复制地址", tab)
        self.copy_urls_button.clicked.connect(self._copy_urls)
        self.copy_urls_button.setEnabled(False)
        copy_row.addWidget(self.copy_urls_button)
        layout.addLayout(copy_row)
        return tab

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.loop_start_button.setEnabled(not busy)
        self.loop_size_combo.setEnabled(not busy)
        self.loop_direction_combo.setEnabled(not busy)
        self.lan_generate_button.setEnabled(not busy)
        self.lan_size_combo.setEnabled(not busy)
        self.lan_delete_button.setEnabled(not busy and self._generated_path is not None)
        self.close_button.setEnabled(not busy)

    def _start_loopback(self) -> None:
        if not self._controller.is_running():
            QMessageBox.warning(self, "服务未运行", "请先在“服务控制”标签页开启服务。")
            return
        size_mib = int(self.loop_size_combo.currentData())
        direction = str(self.loop_direction_combo.currentData())
        self.loop_progress.setValue(0)
        self.loop_result_label.setText("正在测速，请稍候…")
        self._set_busy(True)
        worker = SpeedTestWorker(self._controller, size_mib, direction, self)
        self._loop_worker = worker
        worker.progress.connect(self.loop_progress.setValue)
        worker.result_ready.connect(self._on_loopback_result)
        worker.failed.connect(self._on_loopback_failed)
        worker.finished.connect(self._on_loopback_finished)
        worker.start()

    def _on_loopback_result(self, result: object) -> None:
        if not isinstance(result, LoopbackResult):
            return
        direction = "下载" if result.direction == SPEED_TEST_DIRECTION_DOWNLOAD else "上传"
        self.loop_result_label.setText(
            f"{direction}完成：{format_bytes(result.size_bytes)}，"
            f"平均 {format_speed(result.average_speed)}，"
            f"峰值 {format_speed(result.peak_speed)}，"
            f"用时 {format_duration(result.elapsed)}。"
        )

    def _on_loopback_finished(self) -> None:
        if self._loop_worker is not None:
            self._loop_worker.deleteLater()
            self._loop_worker = None
        self._set_busy(False)

    def _start_lan_file(self) -> None:
        if not self._controller.is_running():
            QMessageBox.warning(self, "服务未运行", "请先在“服务控制”标签页开启服务。")
            return
        root = (
            self._controller.settings.directoryList[0]
            if self._controller.settings.directoryList
            else ""
        )
        if not root or not os.path.isdir(root):
            QMessageBox.warning(self, "目录不可用", "当前服务器根目录不可用。")
            return
        size_mib = int(self.lan_size_combo.currentData())
        self.lan_progress.setValue(0)
        self.lan_status_label.setText("正在生成测速文件，请稍候…")
        self._set_busy(True)
        worker = SpeedTestFileWorker(root, size_mib, self)
        self._file_worker = worker
        worker.progress.connect(self.lan_progress.setValue)
        worker.created.connect(self._on_lan_file_created)
        worker.failed.connect(self._on_file_failed)
        worker.finished.connect(self._on_lan_file_finished)
        worker.start()

    def _on_lan_file_created(self, path: str) -> None:
        self._generated_path = path
        self.lan_progress.setValue(100)
        snapshot = NetworkInfo.get_local_network_info(
            self._controller.settings.IPv4Port,
            self._controller.settings.IPv6Port,
        )
        urls = build_speed_test_urls(snapshot.urls, os.path.basename(path))
        self.lan_url_list.clear()
        self.lan_url_list.addItems(urls)
        self.copy_urls_button.setEnabled(bool(urls))
        self.lan_delete_button.setEnabled(True)
        self.lan_status_label.setText(
            f"已生成 {os.path.basename(path)}（{format_bytes(os.path.getsize(path))}），"
            "请用另一台设备下载该文件。"
        )

    def _on_lan_file_finished(self) -> None:
        if self._file_worker is not None:
            self._file_worker.deleteLater()
            self._file_worker = None
        self._set_busy(False)

    def _on_loopback_failed(self, message: str) -> None:
        self.loop_result_label.setText(f"测速失败：{message}")
        QMessageBox.warning(self, "测速失败", message)

    def _on_file_failed(self, message: str) -> None:
        self.lan_status_label.setText(f"操作失败：{message}")
        QMessageBox.warning(self, "测速失败", message)

    def _copy_urls(self) -> None:
        selected = [item.text() for item in self.lan_url_list.selectedItems()]
        if not selected:
            selected = [
                item.text()
                for index in range(self.lan_url_list.count())
                if (item := self.lan_url_list.item(index)) is not None
            ]
        if selected:
            QApplication.clipboard().setText("\n".join(selected))
            self.lan_status_label.setText("地址已复制到剪贴板。")

    def _delete_lan_file(self) -> None:
        if self._generated_path is None:
            return
        try:
            deleted = delete_speed_test_file(self._generated_path)
        except OSError as exc:
            QMessageBox.warning(self, "删除失败", str(exc))
            return
        self._generated_path = None
        self.lan_url_list.clear()
        self.lan_progress.setValue(0)
        self.lan_status_label.setText("测速文件已删除。" if deleted else "测速文件不存在。")
        self.copy_urls_button.setEnabled(False)
        self.lan_delete_button.setEnabled(False)

    def reject(self) -> None:
        if self._busy:
            QMessageBox.information(self, "测速进行中", "测速进行中，请等待完成后再关闭对话框。")
            return
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._busy:
            QMessageBox.information(self, "测速进行中", "测速进行中，请等待完成后再关闭对话框。")
            event.ignore()
            return
        event.accept()
