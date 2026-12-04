import json
import logging
import os
import tempfile
from typing import Any

import myUtils
import PasswordHash

logger = logging.getLogger("ftpserver")


class Settings:
    """Application settings with strict loading and atomic persistence."""

    encryPasswordPrefix = "ENCRY"
    defaultUserName = "JARK006"
    defaultUserPassword = ""
    CONFIG_FILENAME = "FtpServer.json"
    LEGACY_CONFIG_FILENAME = "ftpServer.json"

    def __init__(self) -> None:
        self.appDirectory = myUtils.getAppDirectory()
        self.savePath = os.path.join(self.appDirectory, self.CONFIG_FILENAME)

        self.directoryList: list[str] = [self.appDirectory]
        self.userName: str = Settings.defaultUserName
        self.userPassword: str = Settings.defaultUserPassword
        self.IPv4Port: int = 21
        self.IPv6Port: int = 0
        self.isGBK: bool = True
        self.isReadOnly: bool = True
        self.isAutoStartServer: bool = False
        self.permitForeignAddresses: bool = False
        self.permitPrivilegedPorts: bool = False
        self.load()

    @staticmethod
    def encry2sha256(input_string: str) -> str:
        """Legacy API retained for old tests and configuration values."""
        return PasswordHash.legacy_sha256(input_string)

    @staticmethod
    def _valid_port(value: Any, default: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            return default
        if not 0 <= value <= 65535:
            return default
        return value

    @staticmethod
    def _valid_bool(value: Any, default: bool) -> bool:
        return value if isinstance(value, bool) else default

    def _read_path(self) -> str | None:
        if os.path.exists(self.savePath):
            return self.savePath
        legacy_path = os.path.join(self.appDirectory, self.LEGACY_CONFIG_FILENAME)
        if os.path.exists(legacy_path):
            return legacy_path
        return None

    def load(self) -> None:
        config_path = self._read_path()
        if config_path is None:
            return

        try:
            with open(config_path, "r", encoding="utf-8") as file:
                variables = json.load(file)
            if not isinstance(variables, dict):
                raise TypeError("配置根节点必须是 JSON 对象")

            directory_list = variables.get("directoryList", [self.appDirectory])
            if not isinstance(directory_list, list):
                directory_list = [self.appDirectory]
            self.directoryList = [d for d in directory_list if isinstance(d, str) and d][:20]
            if not self.directoryList:
                self.directoryList = [self.appDirectory]

            user_name = variables.get("userName", Settings.defaultUserName)
            self.userName = user_name if isinstance(user_name, str) else Settings.defaultUserName
            user_password = variables.get("userPassword", Settings.defaultUserPassword)
            self.userPassword = (
                user_password if isinstance(user_password, str) else Settings.defaultUserPassword
            )
            self.IPv4Port = self._valid_port(variables.get("IPv4Port", 21), 21)
            self.IPv6Port = self._valid_port(variables.get("IPv6Port", 0), 0)
            self.isGBK = self._valid_bool(variables.get("isGBK", True), True)
            self.isReadOnly = self._valid_bool(variables.get("isReadOnly", True), True)
            self.isAutoStartServer = self._valid_bool(
                variables.get("isAutoStartServer", False), False
            )
            self.permitForeignAddresses = self._valid_bool(
                variables.get("permitForeignAddresses", False), False
            )
            self.permitPrivilegedPorts = self._valid_bool(
                variables.get("permitPrivilegedPorts", False), False
            )

            if os.path.normcase(config_path) != os.path.normcase(self.savePath):
                logger.info("检测到旧配置文件，正在迁移为 %s", self.CONFIG_FILENAME)
                self.save()
        except (OSError, ValueError, TypeError) as e:
            logger.error("设置文件读取异常: %s\n%s", config_path, e)

    def save(self) -> None:
        """Persist settings atomically; callers must validate values first."""
        self.directoryList = self.directoryList[:20]
        variables: dict[str, Any] = {
            "directoryList": self.directoryList,
            "userName": self.userName,
            "userPassword": self.userPassword,
            "IPv4Port": self.IPv4Port,
            "IPv6Port": self.IPv6Port,
            "isGBK": self.isGBK,
            "isReadOnly": self.isReadOnly,
            "isAutoStartServer": self.isAutoStartServer,
            "permitForeignAddresses": self.permitForeignAddresses,
            "permitPrivilegedPorts": self.permitPrivilegedPorts,
        }
        temp_path = ""
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=os.path.dirname(self.savePath),
                prefix=".FtpServer-",
                suffix=".tmp",
                delete=False,
            ) as temp_file:
                temp_path = temp_file.name
                json.dump(variables, temp_file, ensure_ascii=False, indent=4)
                temp_file.flush()
                os.fsync(temp_file.fileno())
            os.replace(temp_path, self.savePath)
        except (OSError, ValueError, TypeError) as e:
            logger.error("设置文件保存异常: %s\n%s", self.savePath, e)
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
