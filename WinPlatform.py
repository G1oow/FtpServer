"""Windows-specific integration helpers using the standard library."""

from __future__ import annotations

import logging
import os
import sys
import winreg

logger = logging.getLogger("ftpserver")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "FtpServer"


def _startup_command() -> str:
    executable = os.path.abspath(sys.argv[0])
    if executable.lower().endswith(".exe"):
        return f'"{executable}" --autostart'
    return f'"{sys.executable}" "{executable}" --autostart'


def set_startup(enabled: bool, app_name: str = VALUE_NAME) -> bool:
    """Create or remove the HKCU Run entry for this application."""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        )
    except OSError as exc:
        logger.error("打开开机启动注册表项失败: %s", exc)
        return False

    try:
        if enabled:
            winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, _startup_command())
            remove_legacy_shortcut()
            logger.info("已创建开机启动项: %s", app_name)
        else:
            try:
                winreg.DeleteValue(key, app_name)
            except FileNotFoundError:
                logger.warning("开机启动项不存在: %s", app_name)
            logger.info("已删除开机启动项: %s", app_name)
        return True
    except OSError as exc:
        logger.error("设置开机启动项失败: %s", exc)
        return False
    finally:
        winreg.CloseKey(key)


def is_startup_enabled(app_name: str = VALUE_NAME) -> bool:
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_QUERY_VALUE,
        )
    except OSError:
        return False
    try:
        winreg.QueryValueEx(key, app_name)
        return True
    except OSError:
        return False
    finally:
        winreg.CloseKey(key)


def remove_legacy_shortcut() -> None:
    startup_folder = os.path.join(
        os.environ.get("APPDATA", ""),
        r"Microsoft\Windows\Start Menu\Programs\Startup",
    )
    if not startup_folder:
        return
    shortcut = os.path.join(startup_folder, "FTP文件服务器.lnk")
    try:
        if os.path.exists(shortcut):
            os.remove(shortcut)
            logger.info("已删除旧版开机启动快捷方式: %s", shortcut)
    except OSError as exc:
        logger.warning("删除旧版开机启动快捷方式失败: %s", exc)
