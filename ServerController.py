"""FTP server lifecycle management."""

from __future__ import annotations

import logging
import os
import secrets
import threading
from dataclasses import dataclass

import PasswordHash
import Settings as SettingsModule
import TlsCert
import UserList
from Authorizer import AppAuthorizer
from mypyftpdlib.handlers.ftp.control import FTPHandler
from mypyftpdlib.handlers.ftps.control import TLS_FTPHandler
from mypyftpdlib.servers import ThreadedFTPServer
from TransferMonitor import MonitoredDTPHandler, MonitoredTLS_DTPHandler, TransferMonitor

logger = logging.getLogger("ftpserver")


@dataclass
class ServerRuntime:
    family: str
    server: ThreadedFTPServer
    thread: threading.Thread
    port: int


@dataclass(frozen=True)
class SpeedTestSession:
    """Temporary in-memory FTP account used by the loopback speed test."""

    username: str
    password: str
    root: str


class ServerController:
    """Owns FTP server instances and their worker threads."""

    def __init__(
        self,
        settings: SettingsModule.Settings,
        user_list: UserList.UserList,
        cert_path: str,
        key_path: str,
    ) -> None:
        self.settings = settings
        self.user_list = user_list
        self.cert_path = cert_path
        self.key_path = key_path
        self._runtimes: list[ServerRuntime] = []
        self.transfer_monitor = TransferMonitor()
        self._authorizer: AppAuthorizer | None = None

    def is_running(self) -> bool:
        return any(runtime.thread.is_alive() for runtime in self._runtimes)

    def running_families(self) -> tuple[str, ...]:
        return tuple(runtime.family for runtime in self._runtimes if runtime.thread.is_alive())

    def _build_authorizer(self) -> AppAuthorizer:
        authorizer = AppAuthorizer()
        if self.user_list.isEmpty():
            permission = (
                UserList.PERM_READ_ONLY
                if self.settings.isReadOnly
                else UserList.PERM_READ_WRITE
            )
            if self.settings.userName:
                if not self.settings.userPassword:
                    raise ValueError("请设置密码再启动服务")
                authorizer.add_user(
                    self.settings.userName,
                    self.settings.userPassword,
                    self.settings.directoryList[0],
                    perm=permission,
                )
            else:
                authorizer.add_anonymous(self.settings.directoryList[0], perm=permission)
        else:
            for user_item in self.user_list.userList:
                authorizer.add_user(
                    user_item.userName,
                    user_item.password,
                    user_item.path,
                    perm=user_item.perm,
                )
        return authorizer

    def create_server_handler(
        self,
        authorizer: AppAuthorizer,
        has_tls_cert: bool,
        family: str,
    ) -> type[FTPHandler]:
        base_handler = TLS_FTPHandler if has_tls_cert else FTPHandler
        dtp_base = MonitoredTLS_DTPHandler if has_tls_cert else MonitoredDTPHandler
        monitored_dtp = type(
            f"{family}{dtp_base.__name__}",
            (dtp_base,),
            {"monitor": self.transfer_monitor},
        )
        handler_attrs: dict[str, object] = {
            "authorizer": authorizer,
            "encoding": "gbk" if self.settings.isGBK else "utf8",
            "permit_foreign_addresses": self.settings.permitForeignAddresses,
            "permit_privileged_ports": self.settings.permitPrivilegedPorts,
            "dtp_handler": monitored_dtp,
        }
        if has_tls_cert:
            handler_attrs.update(
                {
                    "certfile": self.cert_path,
                    "keyfile": self.key_path,
                    "tls_control_required": True,
                    "tls_data_required": True,
                    "ssl_context": None,
                }
            )
        return type(f"{family}{base_handler.__name__}", (base_handler,), handler_attrs)


    def start(self) -> list[ServerRuntime]:
        if self._runtimes:
            if self.is_running():
                return list(self._runtimes)
            self._runtimes = []

        self.transfer_monitor.reset()
        authorizer = self._build_authorizer()
        self._authorizer = authorizer
        has_tls = TlsCert.has_tls_cert(self.cert_path, self.key_path)
        candidates: list[tuple[str, str, int]] = []
        if self.settings.IPv4Port > 0:
            candidates.append(("IPv4", "0.0.0.0", self.settings.IPv4Port))
        if self.settings.IPv6Port > 0:
            candidates.append(("IPv6", "::", self.settings.IPv6Port))
        if not candidates:
            raise ValueError("未检测到有效端口，服务无法启动")

        started: list[ServerRuntime] = []
        try:
            for family, host, port in candidates:
                handler = self.create_server_handler(authorizer, has_tls, family)
                server = ThreadedFTPServer((host, port), handler)  # type: ignore[abstract]
                thread = threading.Thread(
                    target=server.serve_forever,
                    name=f"FtpServer-{family}",
                    daemon=True,
                )
                thread.start()
                started.append(ServerRuntime(family, server, thread, port))
                logger.info("%s服务开始运行，端口 %s", family, port)
        except Exception:
            for runtime in started:
                runtime.server.close_all()
                runtime.thread.join(timeout=2)
            self._authorizer = None
            raise

        self._runtimes = started
        return list(started)

    def speed_test_endpoint(self) -> tuple[str, int, bool]:
        """Return (host, port, tls) for a loopback speed test."""
        if not self.is_running():
            raise RuntimeError("服务未运行")
        tls_enabled = TlsCert.has_tls_cert(self.cert_path, self.key_path)
        if self.settings.IPv4Port > 0:
            return "127.0.0.1", self.settings.IPv4Port, tls_enabled
        if self.settings.IPv6Port > 0:
            return "::1", self.settings.IPv6Port, tls_enabled
        raise RuntimeError("没有可用的监听端口")

    def create_speed_test_session(self) -> SpeedTestSession:
        """Create a random, memory-only account with read-write access."""
        if self._authorizer is None:
            raise RuntimeError("服务未运行")
        root = self.settings.directoryList[0] if self.settings.directoryList else ""
        if not root or not os.path.isdir(root):
            raise ValueError("服务器根目录不可用")
        username = f"speedtest_{secrets.token_hex(4)}"
        password = secrets.token_urlsafe(18)
        self._authorizer.add_user(
            username,
            PasswordHash.hash_password(password),
            root,
            perm=UserList.PERM_READ_WRITE,
        )
        return SpeedTestSession(username=username, password=password, root=root)

    def release_speed_test_session(self, session: SpeedTestSession) -> None:
        """Remove a temporary speed-test account if it still exists."""
        authorizer = self._authorizer
        if authorizer is None or not authorizer.has_user(session.username):
            return
        try:
            authorizer.remove_user(session.username)
        except KeyError:
            pass

    def stop(self) -> None:
        runtimes, self._runtimes = self._runtimes, []
        for runtime in runtimes:
            logger.info("%s服务线程正在停止...", runtime.family)
            try:
                runtime.server.close_all()
            except Exception as exc:  # noqa: BLE001
                logger.error("%s服务关闭异常: %s", runtime.family, exc)
            runtime.thread.join(timeout=5)
            if runtime.thread.is_alive():
                logger.warning("%s服务线程未能及时退出", runtime.family)
            else:
                logger.info("%s服务线程已停止", runtime.family)
        self._authorizer = None
