import ftplib
import socket

import pytest

import myUtils
import PasswordHash
import ServerController
import Settings
import UserList
from Authorizer import AppAuthorizer
from mypyftpdlib.handlers import FTPHandler, TLS_FTPHandler


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    return Settings.Settings()


@pytest.fixture
def user_list(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    return UserList.UserList()


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_controller_starts_and_serves(settings, user_list, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (root / "hello.txt").write_text("hello", encoding="utf-8")
    settings.directoryList = [str(root)]
    settings.userName = "alice"
    settings.userPassword = PasswordHash.hash_password("secret")
    settings.isReadOnly = False
    settings.IPv4Port = free_port()
    settings.IPv6Port = 0

    controller = ServerController.ServerController(
        settings, user_list, str(tmp_path / "missing.crt"), str(tmp_path / "missing.key")
    )
    controller.start()
    try:
        host, port = "127.0.0.1", settings.IPv4Port
        ftp = ftplib.FTP()
        ftp.connect(host, port, timeout=10)
        ftp.login("alice", "secret")
        assert "hello.txt" in ftp.nlst()
        ftp.quit()
        assert controller.is_running()
        assert controller.running_families() == ("IPv4",)
    finally:
        controller.stop()
    assert not controller.is_running()


def test_bind_failure_does_not_leave_running_runtime(settings, user_list, monkeypatch):
    settings.directoryList = [str(settings.appDirectory)]
    settings.userName = ""
    settings.IPv4Port = 2121
    settings.IPv6Port = 0

    class BrokenServer:
        def __init__(self, address, handler):
            raise OSError("bind failed")

    monkeypatch.setattr(ServerController, "ThreadedFTPServer", BrokenServer)
    controller = ServerController.ServerController(
        settings, user_list, "missing.crt", "missing.key"
    )

    with pytest.raises(OSError, match="bind failed"):
        controller.start()
    assert not controller.is_running()


def test_create_plain_handler(settings, user_list):
    settings.isGBK = True
    controller = ServerController.ServerController(
        settings, user_list, "missing.crt", "missing.key"
    )
    authorizer = AppAuthorizer()
    handler = controller.create_server_handler(authorizer, False, "IPv4")
    assert issubclass(handler, FTPHandler)
    assert not issubclass(handler, TLS_FTPHandler)
    assert handler.authorizer is authorizer
    assert handler.encoding == "gbk"
    assert handler.permit_foreign_addresses is False


def test_create_tls_handler(settings, user_list, tmp_path):
    settings.isGBK = False
    controller = ServerController.ServerController(
        settings,
        user_list,
        str(tmp_path / "ftpServer.crt"),
        str(tmp_path / "ftpServer.key"),
    )
    authorizer = AppAuthorizer()
    handler = controller.create_server_handler(authorizer, True, "IPv6")
    assert issubclass(handler, TLS_FTPHandler)
    assert handler.certfile == controller.cert_path
    assert handler.keyfile == controller.key_path
    assert handler.tls_control_required is True
    assert handler.tls_data_required is True
