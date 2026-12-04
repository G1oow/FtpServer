"""Qt main window and dialogs for the FTP server."""

from __future__ import annotations

import logging
import os

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import LogView
import myUtils
import NetworkInfo
import PasswordHash
import ServerController
import Settings
import SingleInstance
import SpeedTest
import Theme
import TlsCert
import TransferDashboard
import UserList
import WinPlatform
from LogBridge import LogEmitter

logger = logging.getLogger("ftpserver")


def _apply_pill_state(widget: QWidget, running: bool) -> None:
    """Repaint a widget after flipping the dynamic state property."""
    widget.setProperty("state", "running" if running else "idle")
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class HelpDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("帮助")
        self.resize(760, 620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        title = QLabel("使用帮助", self)
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        browser = QTextBrowser(self)
        browser.setObjectName("docView")
        browser.setOpenExternalLinks(True)
        browser.setPlainText(myUtils.helpTips)
        layout.addWidget(browser, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close_button = QPushButton("关闭", self)
        close_button.setProperty("variant", "outline")
        close_button.clicked.connect(self.reject)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("关于")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(6)
        title = QLabel(f"{myUtils.appLabel} {myUtils.appVersion}", self)
        title.setObjectName("brandTitle")
        layout.addWidget(title)
        author = QLabel(f"开发者 {myUtils.appAuthor}", self)
        author.setObjectName("cardCaption")
        layout.addWidget(author)
        layout.addSpacing(10)
        links = QTextBrowser(self)
        links.setOpenExternalLinks(True)
        links.setHtml(
            f"<p><a href='{myUtils.githubLink}'>Github</a></p>"
            f"<p><a href='{myUtils.releaseLink}'>Release</a></p>"
            f"<p><a href='{myUtils.lanzouLink}'>蓝奏云</a> (提取码: 6666)</p>"
            f"<p><a href='{myUtils.baiduLink}'>百度云</a> (提取码: 6666)</p>"
        )
        links.setMaximumHeight(150)
        layout.addWidget(links)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        ok_button = QPushButton("确定", self)
        ok_button.setProperty("variant", "primary")
        ok_button.clicked.connect(self.accept)
        buttons.addWidget(ok_button)
        layout.addLayout(buttons)


class MainWindow(QMainWindow):
    def __init__(
        self,
        settings: Settings.Settings,
        user_list: UserList.UserList,
        controller: ServerController.ServerController,
        log_emitter: LogEmitter,
        app_icon: QIcon,
        single_instance: SingleInstance.SingleInstance | None = None,
    ) -> None:
        super().__init__()
        Theme.apply_theme()
        self._settings = settings
        self._user_list = user_list
        self._controller = controller
        self._single_instance = single_instance
        self._password_dirty = False
        self._exiting = False

        self.setWindowTitle(myUtils.windowsTitle)
        self.setWindowIcon(app_icon)
        self.setMinimumSize(980, 680)
        self.resize(1140, 780)
        self._build_ui(app_icon)
        log_emitter.message.connect(self._append_log)
        self._refresh_tips()
        self._sync_startup_action()
        self._set_running(False)

    # --- UI construction

    def _build_ui(self, app_icon: QIcon) -> None:
        central = Theme.GlowBackground(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header(app_icon))

        content = QWidget(central)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 16, 24, 22)
        content_layout.setSpacing(0)
        self.tabs = QTabWidget(content)
        self.tabs.setObjectName("mainTabs")
        self.tabs.addTab(self._build_service_tab(), "服务控制")
        self.tabs.addTab(self._build_monitor_tab(), "传输监控")
        content_layout.addWidget(self.tabs, 1)
        root.addWidget(content, 1)

        self._active_transfers = 0
        self._current_speed = 0.0
        self._running = False
        self.transfer_dashboard.summary_changed.connect(self._on_transfer_summary)

        self._load_settings_to_controls()
        self._setup_tray(app_icon)

    def _build_header(self, app_icon: QIcon) -> QFrame:
        header = QFrame(self)
        header.setObjectName("appHeader")
        header.setFixedHeight(60)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(24, 0, 20, 0)
        layout.setSpacing(12)

        mark = QLabel(header)
        mark.setFixedSize(26, 26)
        mark.setPixmap(app_icon.pixmap(26, 26))
        layout.addWidget(mark)

        title = QLabel(myUtils.appLabel, header)
        title.setObjectName("brandTitle")
        layout.addWidget(title)

        badge = QLabel(myUtils.appVersion, header)
        badge.setObjectName("versionBadge")
        layout.addWidget(badge)
        layout.addStretch(1)

        self._status_pill = QFrame(header)
        self._status_pill.setObjectName("statusPill")
        pill_layout = QHBoxLayout(self._status_pill)
        pill_layout.setContentsMargins(11, 5, 13, 5)
        pill_layout.setSpacing(7)
        self._status_dot = QFrame(self._status_pill)
        self._status_dot.setObjectName("statusDot")
        self._status_dot.setFixedSize(8, 8)
        self.status_label = QLabel("服务未运行", self._status_pill)
        self.status_label.setObjectName("statusText")
        pill_layout.addWidget(self._status_dot)
        pill_layout.addWidget(self.status_label)
        layout.addWidget(self._status_pill)

        help_button = QPushButton("帮助", header)
        help_button.setProperty("variant", "ghost")
        help_button.setProperty("size", "sm")
        help_button.clicked.connect(self._show_help)
        layout.addWidget(help_button)

        about_button = QPushButton("关于", header)
        about_button.setProperty("variant", "ghost")
        about_button.setProperty("size", "sm")
        about_button.clicked.connect(self._show_about)
        layout.addWidget(about_button)
        return header

    def _build_service_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(14)

        columns = QHBoxLayout()
        columns.setSpacing(14)
        columns.addWidget(self._build_share_card(page), 3)
        columns.addWidget(self._build_service_card(page), 4)
        layout.addLayout(columns)
        layout.addWidget(self._build_address_card(page))
        layout.addWidget(self._build_log_card(page), 1)
        return page

    def _build_monitor_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel("实时传输监控", page)
        title.setObjectName("pageTitle")
        caption = QLabel("每 500ms 刷新", page)
        caption.setObjectName("cardCaption")
        self.speed_test_button = QPushButton("测速…", page)
        self.speed_test_button.setProperty("variant", "outline")
        self.speed_test_button.clicked.connect(self._open_speed_test)
        header.addWidget(title)
        header.addWidget(caption)
        header.addStretch(1)
        header.addWidget(self.speed_test_button)
        layout.addLayout(header)

        self.transfer_dashboard = TransferDashboard.TransferDashboard(
            self._controller.transfer_monitor, page
        )
        layout.addWidget(self.transfer_dashboard, 1)
        return page

    def _build_share_card(self, parent: QWidget) -> Theme.Card:
        card = Theme.Card("共享目录", "选择对局域网开放的本机文件夹", parent)

        self.directory_combo = QComboBox(card)
        self.directory_combo.setEditable(True)
        self.directory_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.directory_combo.setMinimumWidth(220)
        self.pick_dir_button = QPushButton("选择", card)
        self.pick_dir_button.clicked.connect(self._pick_directory)
        self.delete_dir_button = QPushButton("移除", card)
        self.delete_dir_button.setProperty("variant", "ghost")
        self.delete_dir_button.clicked.connect(self._delete_directory)
        directory_row = QHBoxLayout()
        directory_row.setSpacing(8)
        directory_row.addWidget(self.directory_combo, 1)
        directory_row.addWidget(self.pick_dir_button)
        directory_row.addWidget(self.delete_dir_button)
        card.add_layout(directory_row)

        self.user_name_edit = QLineEdit(card)
        self.user_name_edit.setMinimumWidth(140)
        self.password_edit = QLineEdit(card)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setMinimumWidth(140)
        self.password_edit.textEdited.connect(self._on_password_edited)
        fields = QHBoxLayout()
        fields.setSpacing(12)
        fields.addWidget(self._field("用户名", self.user_name_edit), 1)
        fields.addWidget(self._field("密码", self.password_edit), 1)
        card.add_layout(fields)
        card.add_stretch()
        return card

    def _build_service_card(self, parent: QWidget) -> Theme.Card:
        card = Theme.Card("服务设置", "端口、编码与默认权限", parent)

        self.start_button = QPushButton("开启", card)
        self.start_button.setProperty("variant", "primary")
        self.start_button.clicked.connect(self.start_server)
        card.add_header_action(self.start_button)

        self.stop_button = QPushButton("停止", card)
        self.stop_button.setProperty("variant", "danger")
        self.stop_button.clicked.connect(self.stop_server)
        card.add_header_action(self.stop_button)

        self.ipv4_port_spin = QSpinBox(card)
        self.ipv6_port_spin = QSpinBox(card)
        for spin in (self.ipv4_port_spin, self.ipv6_port_spin):
            spin.setRange(0, 65535)
            spin.setSpecialValueText("禁用")
        ports = QHBoxLayout()
        ports.setSpacing(12)
        ports.addWidget(self._field("IPv4 端口", self.ipv4_port_spin), 1)
        ports.addWidget(self._field("IPv6 端口", self.ipv6_port_spin), 1)
        card.add_layout(ports)

        self.utf8_radio = QRadioButton("UTF-8", card)
        self.gbk_radio = QRadioButton("GBK", card)
        self.encoding_group = QButtonGroup(self)
        self.encoding_group.addButton(self.utf8_radio)
        self.encoding_group.addButton(self.gbk_radio)

        self.readwrite_radio = QRadioButton("读写", card)
        self.readonly_radio = QRadioButton("只读", card)
        self.permission_group = QButtonGroup(self)
        self.permission_group.addButton(self.readwrite_radio)
        self.permission_group.addButton(self.readonly_radio)

        modes = QHBoxLayout()
        modes.setSpacing(12)
        modes.addWidget(
            self._field("编码", self._segmented([self.utf8_radio, self.gbk_radio], card)),
            1,
        )
        modes.addWidget(
            self._field("权限", self._segmented([self.readwrite_radio, self.readonly_radio], card)),
            1,
        )
        card.add_layout(modes)

        self.auto_start_checkbox = Theme.ToggleSwitch(card)
        self.auto_start_checkbox.setChecked(self._settings.isAutoStartServer)
        auto_hint = QLabel("下次打开软件后自动隐藏窗口并启动服务", card)
        auto_hint.setObjectName("cardCaption")
        auto_row = QHBoxLayout()
        auto_row.setSpacing(10)
        auto_row.addWidget(self.auto_start_checkbox)
        auto_row.addWidget(auto_hint, 1)
        card.add_layout(auto_row)
        card.add_stretch()
        return card

    def _build_address_card(self, parent: QWidget) -> Theme.Card:
        card = Theme.Card("访问地址", "右键可复制，局域网内其他设备用这些地址连接", parent)
        self.tips_text = QPlainTextEdit(card)
        self.tips_text.setObjectName("tipsBox")
        self.tips_text.setReadOnly(True)
        self.tips_text.setMaximumBlockCount(200)
        self.tips_text.setFixedHeight(100)
        self.tips_text.setFont(Theme.mono_font(9.0))
        self.tips_text.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tips_text.customContextMenuRequested.connect(self._tips_context_menu)
        card.add(self.tips_text)
        return card

    def _build_log_card(self, parent: QWidget) -> Theme.Card:
        card = Theme.Card("运行日志", "关键事件与传输记录", parent)
        self.log_view = LogView.LogView(card)
        card.add(self.log_view, 1)
        return card

    def _field(self, label: str, widget: QWidget) -> QWidget:
        """Stack a caption above a control, as the design system's form field."""
        holder = QWidget(self)
        holder.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        caption = QLabel(label, holder)
        caption.setObjectName("fieldLabel")
        layout.addWidget(caption)
        layout.addWidget(widget)
        return holder

    def _segmented(self, buttons: list[QRadioButton], parent: QWidget) -> QFrame:
        """Group exclusive radios into a pill-shaped segmented control."""
        frame = QFrame(parent)
        frame.setObjectName("segmented")
        frame.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        for button in buttons:
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            layout.addWidget(button)
        return frame

    def _setup_tray(self, app_icon: QIcon) -> None:
        self.tray_icon = QSystemTrayIcon(app_icon, self)
        self.tray_icon.setToolTip(myUtils.windowsTitle)
        menu = QMenu(self)
        show_action = QAction("显示", self)
        show_action.triggered.connect(self.show_from_tray)
        menu.addAction(show_action)
        menu.addSeparator()
        self.startup_action = QAction("设为开机启动", self)
        self.startup_action.setCheckable(True)
        self.startup_action.triggered.connect(self._toggle_startup)
        menu.addAction(self.startup_action)
        generate_action = QAction("生成 TLS/SSL 证书 (启用FTPS)", self)
        generate_action.triggered.connect(self.generate_tls_cert)
        menu.addAction(generate_action)
        remove_action = QAction("移除 TLS/SSL 证书 (禁用FTPS)", self)
        remove_action.triggered.connect(self.remove_tls_cert)
        menu.addAction(remove_action)
        menu.addSeparator()
        exit_action = QAction("退出", self)
        exit_action.triggered.connect(self.exit_app)
        menu.addAction(exit_action)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self._tray_activated)
        self.tray_icon.show()

    # --- settings and state

    def _load_settings_to_controls(self) -> None:
        self.directory_combo.clear()
        self.directory_combo.addItems(self._settings.directoryList)
        self.directory_combo.setCurrentIndex(0)
        line_edit = self.directory_combo.lineEdit()
        if line_edit is not None:
            line_edit.setCursorPosition(0)
        self.user_name_edit.setText(self._settings.userName)
        self.password_edit.setText("******" if self._settings.userPassword else "")
        self.ipv4_port_spin.setValue(self._settings.IPv4Port)
        self.ipv6_port_spin.setValue(self._settings.IPv6Port)
        self.gbk_radio.setChecked(self._settings.isGBK)
        self.utf8_radio.setChecked(not self._settings.isGBK)
        self.readonly_radio.setChecked(self._settings.isReadOnly)
        self.readwrite_radio.setChecked(not self._settings.isReadOnly)
        self.auto_start_checkbox.setChecked(self._settings.isAutoStartServer)

    def _on_password_edited(self, _text: str) -> None:
        self._password_dirty = True

    def _apply_settings(self) -> bool:
        directory = self.directory_combo.currentText().strip()
        if not directory or not os.path.isdir(directory):
            QMessageBox.critical(self, "路径异常", f"路径不存在或不是目录:\n{directory}")
            return False
        self._settings.directoryList = [directory] + [
            item for item in self._settings.directoryList if item != directory
        ]
        self._settings.directoryList = self._settings.directoryList[:20]
        self.directory_combo.clear()
        self.directory_combo.addItems(self._settings.directoryList)
        self.directory_combo.setCurrentIndex(0)

        self._settings.userName = self.user_name_edit.text().strip()
        self._settings.isGBK = self.gbk_radio.isChecked()
        self._settings.isReadOnly = self.readonly_radio.isChecked()
        self._settings.isAutoStartServer = self.auto_start_checkbox.isChecked()
        self._settings.IPv4Port = self.ipv4_port_spin.value()
        self._settings.IPv6Port = self.ipv6_port_spin.value()

        if self._password_dirty:
            password = self.password_edit.text()
            self._settings.userPassword = (
                PasswordHash.hash_password(password) if password else ""
            )
            self.password_edit.setText("******" if password else "")
            self._password_dirty = False

        self._settings.save()
        return True

    def _set_running(self, running: bool) -> None:
        self._running = running
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        self.speed_test_button.setEnabled(running)
        for widget in (
            self.user_name_edit,
            self.password_edit,
            self.ipv4_port_spin,
            self.ipv6_port_spin,
            self.utf8_radio,
            self.gbk_radio,
            self.readwrite_radio,
            self.readonly_radio,
            self.directory_combo,
            self.pick_dir_button,
            self.delete_dir_button,
        ):
            widget.setEnabled(not running)
        self._update_status()

    def _on_transfer_summary(self, active_count: int, speed: float) -> None:
        self._active_transfers = active_count
        self._current_speed = speed
        self._update_status()

    def _update_status(self) -> None:
        if self._running:
            text = (
                f"服务运行中 · 任务 {self._active_transfers} · "
                f"{TransferDashboard.format_speed(self._current_speed)}"
            )
        else:
            text = "服务未运行"
        self.status_label.setText(text)
        for widget in (self._status_pill, self._status_dot, self.status_label):
            _apply_pill_state(widget, self._running)
        if hasattr(self, "tray_icon"):
            tooltip = myUtils.windowsTitle
            if self._running:
                tooltip = f"{tooltip}\n{text}"
            self.tray_icon.setToolTip(tooltip)

    def _refresh_tips(self) -> None:
        snapshot = NetworkInfo.get_local_network_info(
            self._settings.IPv4Port,
            self._settings.IPv6Port,
        )
        self.tips_text.setPlainText(snapshot.tips)
        self._urls = snapshot.urls

    # --- server actions

    def start_server(self, silent: bool = False) -> None:
        if self._controller.is_running():
            logger.info("服务正在运行")
            return
        if not self._apply_settings():
            return

        self._user_list.load()

        if (
            self._user_list.isEmpty()
            and not self._settings.userName
            and not self._settings.isReadOnly
        ):
            logger.warning("警告：当前允许【匿名用户】登录，且拥有【写入、修改】文件权限。")
            logger.warning("若是安全的内网环境可忽略以上警告，否则【匿名用户】应当选择【只读】权限。")
        snapshot = NetworkInfo.get_local_network_info(
            self._settings.IPv4Port,
            self._settings.IPv6Port,
        )
        self.tips_text.setPlainText(snapshot.tips)
        self._urls = snapshot.urls
        if not snapshot.urls:
            message = "!!! 本机没有检测到网络IP, 请检查端口设置或网络连接, 或稍后重试 !!!"
            logger.warning(message)
            if not silent:
                QMessageBox.critical(self, "网络或端口设置异常", message)
            return

        try:
            self._controller.start()
        except Exception as exc:  # noqa: BLE001
            logger.error("启动服务失败: %s", exc)
            if not silent:
                QMessageBox.critical(self, "启动异常", f"无法启动服务:\n{exc}")
            self._set_running(False)
            return

        self.transfer_dashboard.reset_view()
        self._set_running(True)
        if self._user_list.isEmpty():
            logger.info(
                "用户: %s | 权限: %s | 编码: %s | 目录: %s",
                self._settings.userName or "匿名访问(anonymous)",
                "只读" if self._settings.isReadOnly else "读写",
                "GBK" if self._settings.isGBK else "UTF-8",
                self._settings.directoryList[0],
            )
        else:
            self._user_list.printUserList()
        logger.info("服务已启动，监听地址: %s", ", ".join(snapshot.urls))

    def stop_server(self) -> None:
        self._controller.stop()
        self._set_running(False)
        logger.info("服务已停止")

    # --- directory actions

    def _pick_directory(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, "选择目录", self.directory_combo.currentText()
        )
        if not directory:
            return
        items = [directory] + [
            self.directory_combo.itemText(i)
            for i in range(self.directory_combo.count())
            if self.directory_combo.itemText(i) != directory
        ]
        self.directory_combo.clear()
        self.directory_combo.addItems(items)
        self.directory_combo.setCurrentIndex(0)

    def _delete_directory(self) -> None:
        items = [
            self.directory_combo.itemText(i) for i in range(self.directory_combo.count())
        ]
        current = self.directory_combo.currentText()
        if len(items) <= 1:
            self.directory_combo.clear()
            self.directory_combo.addItem(self._settings.appDirectory)
            return
        items = [item for item in items if item != current]
        self.directory_combo.clear()
        self.directory_combo.addItems(items)
        self.directory_combo.setCurrentIndex(0)

    # --- TLS and startup actions

    def generate_tls_cert(self) -> None:
        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            TlsCert.generate_tls_cert(myUtils.certFilePath(), myUtils.keyFilePath())
            logger.info("已生成 TLS/SSL 证书，重启服务器后可启用 FTPS")
            QMessageBox.information(
                self,
                "证书已生成",
                "TLS/SSL 证书已生成，重启服务器后可启用 FTPS。",
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("生成 TLS/SSL 证书失败: %s", exc)
            QMessageBox.critical(self, "证书生成失败", str(exc))
        finally:
            QApplication.restoreOverrideCursor()

    def remove_tls_cert(self) -> None:
        TlsCert.remove_tls_cert(myUtils.certFilePath(), myUtils.keyFilePath())
        logger.info("TLS/SSL 证书已移除")

    def _toggle_startup(self, checked: bool) -> None:
        if not WinPlatform.set_startup(checked):
            self.startup_action.setChecked(not checked)
            QMessageBox.warning(self, "开机启动设置失败", "无法修改开机启动项，请查看日志。")

    def _sync_startup_action(self) -> None:
        self.startup_action.setChecked(WinPlatform.is_startup_enabled())

    # --- dialogs and tray

    def _show_help(self) -> None:
        HelpDialog(self).exec()

    def _show_about(self) -> None:
        AboutDialog(self).exec()

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_from_tray()

    def show_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _open_speed_test(self) -> None:
        if not self._controller.is_running():
            QMessageBox.information(self, "服务未运行", "请先开启服务后再测速。")
            return
        SpeedTest.SpeedTestDialog(self._controller, self).exec()

    def _append_log(
        self,
        levelno: int,
        levelname: str,
        timestamp: str,
        message: str,
        category: str,
    ) -> None:
        self.log_view.append_record(levelno, levelname, timestamp, message, category)

    def _tips_context_menu(self, position: QPoint) -> None:
        menu = QMenu(self.tips_text)
        for url in getattr(self, "_urls", []):
            action = menu.addAction(f"复制 {url}")
            action.triggered.connect(
                lambda checked=False, value=url: QApplication.clipboard().setText(value)
            )
        if not menu.isEmpty():
            menu.exec(self.tips_text.mapToGlobal(position))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._exiting:
            event.accept()
            return
        event.ignore()
        self.hide()
        if self.tray_icon.isVisible():
            self.tray_icon.showMessage(
                myUtils.appLabel,
                "程序已最小化到托盘，右键托盘图标可退出。",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def exit_app(self) -> None:
        self._save_settings_on_exit()
        self._exiting = True
        self._controller.stop()
        if self._single_instance is not None:
            self._single_instance.release()
        self.tray_icon.hide()
        QApplication.quit()

    def _save_settings_on_exit(self) -> None:
        directory = self.directory_combo.currentText().strip()
        if directory:
            self._settings.directoryList = [directory] + [
                item for item in self._settings.directoryList if item != directory
            ]
            self._settings.directoryList = self._settings.directoryList[:20]
        self._settings.userName = self.user_name_edit.text().strip()
        self._settings.isGBK = self.gbk_radio.isChecked()
        self._settings.isReadOnly = self.readonly_radio.isChecked()
        self._settings.isAutoStartServer = self.auto_start_checkbox.isChecked()
        self._settings.IPv4Port = self.ipv4_port_spin.value()
        self._settings.IPv6Port = self.ipv6_port_spin.value()
        if self._password_dirty:
            password = self.password_edit.text()
            self._settings.userPassword = (
                PasswordHash.hash_password(password) if password else ""
            )
        self._settings.save()

    def close_for_exit(self) -> None:
        self._exiting = True
        self.close()
