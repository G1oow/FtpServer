"""Qt main window and dialogs for the FTP server."""

from __future__ import annotations

import logging
import os

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSystemTrayIcon,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import myUtils
import NetworkInfo
import PasswordHash
import ServerController
import Settings
import SingleInstance
import TlsCert
import UserList
import WinPlatform
from LogBridge import LogEmitter

logger = logging.getLogger("ftpserver")


class HelpDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("帮助")
        self.resize(700, 560)
        layout = QVBoxLayout(self)
        browser = QTextBrowser(self)
        browser.setOpenExternalLinks(True)
        browser.setPlainText(myUtils.helpTips)
        layout.addWidget(browser)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=self)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("关于")
        self.setMinimumWidth(430)
        layout = QVBoxLayout(self)
        title = QLabel(f"{myUtils.appLabel} {myUtils.appVersion}", self)
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)
        layout.addWidget(QLabel(f"开发者: {myUtils.appAuthor}", self))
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
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, parent=self)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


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
        self._settings = settings
        self._user_list = user_list
        self._controller = controller
        self._single_instance = single_instance
        self._password_dirty = False
        self._exiting = False

        self.setWindowTitle(myUtils.windowsTitle)
        self.setWindowIcon(app_icon)
        self.setMinimumSize(720, 560)
        self._build_ui(app_icon)
        log_emitter.message.connect(self._append_log)
        self._refresh_tips()
        self._sync_startup_action()
        self._set_running(False)

    # --- UI construction

    def _build_ui(self, app_icon: QIcon) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        toolbar = QHBoxLayout()
        self.start_button = QPushButton("开启", self)
        self.start_button.clicked.connect(self.start_server)
        self.stop_button = QPushButton("停止", self)
        self.stop_button.clicked.connect(self.stop_server)
        self.pick_dir_button = QPushButton("选择目录", self)
        self.pick_dir_button.clicked.connect(self._pick_directory)
        self.directory_combo = QComboBox(self)
        self.directory_combo.setEditable(True)
        self.directory_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.directory_combo.setMinimumWidth(300)
        self.delete_dir_button = QPushButton("X", self)
        self.delete_dir_button.setFixedWidth(32)
        self.delete_dir_button.clicked.connect(self._delete_directory)
        help_button = QPushButton("帮助", self)
        help_button.clicked.connect(self._show_help)
        about_button = QPushButton("关于", self)
        about_button.clicked.connect(self._show_about)

        toolbar.addWidget(self.start_button)
        toolbar.addWidget(self.stop_button)
        toolbar.addWidget(self.pick_dir_button)
        toolbar.addWidget(self.directory_combo, 1)
        toolbar.addWidget(self.delete_dir_button)
        toolbar.addWidget(help_button)
        toolbar.addWidget(about_button)
        root.addLayout(toolbar)

        settings_layout = QGridLayout()
        settings_layout.addWidget(self._build_user_group(), 0, 0)
        settings_layout.addWidget(self._build_port_group(), 0, 1)
        settings_layout.addWidget(self._build_encoding_group(), 0, 2)
        settings_layout.addWidget(self._build_permission_group(), 0, 3)
        self.auto_start_checkbox = QCheckBox("下次打开软件后自动\n隐藏窗口并启动服务", self)
        self.auto_start_checkbox.setChecked(self._settings.isAutoStartServer)
        settings_layout.addWidget(self.auto_start_checkbox, 0, 4)
        root.addLayout(settings_layout)

        self.tips_text = QPlainTextEdit(self)
        self.tips_text.setReadOnly(True)
        self.tips_text.setMaximumBlockCount(200)
        self.tips_text.setMinimumHeight(100)
        self.tips_text.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tips_text.customContextMenuRequested.connect(self._tips_context_menu)
        root.addWidget(self.tips_text)

        self.log_text = QPlainTextEdit(self)
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumBlockCount(1000)
        root.addWidget(self.log_text, 1)

        self.status_label = QLabel("服务未运行", self)
        self.statusBar().addWidget(self.status_label)

        self._load_settings_to_controls()
        self._setup_tray(app_icon)

    def _build_user_group(self) -> QGroupBox:
        group = QGroupBox("用户", self)
        form = QFormLayout(group)
        self.user_name_edit = QLineEdit(self)
        self.user_name_edit.setMinimumWidth(150)
        self.password_edit = QLineEdit(self)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setMinimumWidth(150)
        self.password_edit.textEdited.connect(self._on_password_edited)
        form.addRow("用户", self.user_name_edit)
        form.addRow("密码", self.password_edit)
        return group

    def _build_port_group(self) -> QGroupBox:
        group = QGroupBox("端口", self)
        form = QFormLayout(group)
        self.ipv4_port_spin = QSpinBox(self)
        self.ipv6_port_spin = QSpinBox(self)
        for spin in (self.ipv4_port_spin, self.ipv6_port_spin):
            spin.setRange(0, 65535)
            spin.setSpecialValueText("禁用")
        form.addRow("IPv4端口", self.ipv4_port_spin)
        form.addRow("IPv6端口", self.ipv6_port_spin)
        return group

    def _build_encoding_group(self) -> QGroupBox:
        group = QGroupBox("编码", self)
        layout = QVBoxLayout(group)
        self.utf8_radio = QRadioButton("UTF-8 编码", self)
        self.gbk_radio = QRadioButton("GBK 编码", self)
        self.encoding_group = QButtonGroup(self)
        self.encoding_group.addButton(self.utf8_radio)
        self.encoding_group.addButton(self.gbk_radio)
        layout.addWidget(self.utf8_radio)
        layout.addWidget(self.gbk_radio)
        return group

    def _build_permission_group(self) -> QGroupBox:
        group = QGroupBox("权限", self)
        layout = QVBoxLayout(group)
        self.readwrite_radio = QRadioButton("读写", self)
        self.readonly_radio = QRadioButton("只读", self)
        self.permission_group = QButtonGroup(self)
        self.permission_group.addButton(self.readwrite_radio)
        self.permission_group.addButton(self.readonly_radio)
        layout.addWidget(self.readwrite_radio)
        layout.addWidget(self.readonly_radio)
        return group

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
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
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
        self.status_label.setText("服务运行中" if running else "服务未运行")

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

        self._set_running(True)
        if self._user_list.isEmpty():
            logger.info(
                "用户: %s\n权限: %s\n编码: %s\n目录: %s",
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

    def _append_log(self, message: str) -> None:
        self.log_text.appendPlainText(message)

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
