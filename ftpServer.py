"""FTP Server with a Qt graphical interface.

一个带图形界面的 FTP 服务器。
Author: JARK006
Github: https://github.com/jark006/FtpServer
License: MIT License
"""

from __future__ import annotations

import argparse
import logging
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import LogBridge
import MainWindow
import myUtils
import ServerController
import Settings
import SingleInstance
import Theme
import UserList

appLabel = "FTP文件服务器"
appVersion = "v1.27"
appAuthor = "JARK006"
githubLink = "https://github.com/jark006/FtpServer"
releaseLink = "https://github.com/jark006/FtpServer/releases"
lanzouLink = "https://jark006.lanzout.com/b0koxtm7g"
baiduLink = "https://pan.baidu.com/s/1955qjdrnPtxhNhtksjqvfg?pwd=6666"
windowsTitle = f"{appLabel} {appVersion}"

logger = logging.getLogger("ftpserver")


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=appLabel)
    parser.add_argument("--autostart", action="store_true", help="隐藏窗口启动")
    parser.add_argument("--version", action="version", version=appVersion)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)

    myUtils.appLabel = appLabel
    myUtils.appVersion = appVersion
    myUtils.appAuthor = appAuthor
    myUtils.windowsTitle = windowsTitle

    app = QApplication(sys.argv)
    app.setApplicationName(appLabel)
    app.setApplicationDisplayName(appLabel)
    app.setQuitOnLastWindowClosed(False)
    icon = myUtils.load_app_icon()
    app.setWindowIcon(icon)
    Theme.apply_theme(app)

    emitter = LogBridge.LogEmitter()
    LogBridge.setup_logging(emitter)

    settings = Settings.Settings()
    user_list = UserList.UserList()
    controller = ServerController.ServerController(
        settings,
        user_list,
        myUtils.certFilePath(),
        myUtils.keyFilePath(),
    )
    single_instance = SingleInstance.SingleInstance()
    if not single_instance.acquire():
        logger.info("已有实例正在运行，已请求显示原窗口")
        return 0

    window = MainWindow.MainWindow(
        settings,
        user_list,
        controller,
        emitter,
        icon,
        single_instance,
    )
    single_instance.activated.connect(window.show_from_tray)

    def shutdown() -> None:
        controller.stop()
        single_instance.release()

    app.aboutToQuit.connect(shutdown)

    hide_window = args.autostart or settings.isAutoStartServer
    if hide_window:
        window.hide()
    else:
        window.show()

    if settings.isAutoStartServer:
        QTimer.singleShot(0, lambda: window.start_server(silent=True))

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
