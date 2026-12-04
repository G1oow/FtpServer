import ftplib
import io
import socket
import time

import pytest

import myUtils
import PasswordHash
import ServerController
import Settings
import SpeedTest
import TlsCert
import TransferMonitor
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
    assert issubclass(handler.dtp_handler, TransferMonitor.MonitoredDTPHandler)
    assert handler.dtp_handler.monitor is controller.transfer_monitor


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
    assert issubclass(handler.dtp_handler, TransferMonitor.MonitoredTLS_DTPHandler)
    assert handler.dtp_handler.monitor is controller.transfer_monitor
    assert handler.keyfile == controller.key_path
    assert handler.tls_control_required is True
    assert handler.tls_data_required is True


def _running_controller(settings, user_list, tmp_path):
    root = tmp_path / "served"
    root.mkdir()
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
    return controller, root


def test_transfer_monitor_records_upload_and_download(settings, user_list, tmp_path):
    controller, _root = _running_controller(settings, user_list, tmp_path)
    payload = b"x" * (256 * 1024)
    try:
        ftp = ftplib.FTP()
        ftp.connect("127.0.0.1", settings.IPv4Port, timeout=10)
        ftp.login("alice", "secret")
        ftp.storbinary("STOR upload.bin", io.BytesIO(payload))
        received = bytearray()
        ftp.retrbinary("RETR upload.bin", received.extend)
        ftp.quit()
        assert bytes(received) == payload

        deadline = time.time() + 3
        snapshot = controller.transfer_monitor.snapshot()
        while time.time() < deadline and len(snapshot.completed) < 2:
            time.sleep(0.05)
            snapshot = controller.transfer_monitor.snapshot()
        directions = {record.direction for record in snapshot.completed}
        assert TransferMonitor.UPLOAD in directions
        assert TransferMonitor.DOWNLOAD in directions
        assert snapshot.total_uploaded >= len(payload)
        assert snapshot.total_downloaded >= len(payload)
    finally:
        controller.stop()


def test_speed_test_session_is_temporary(settings, user_list, tmp_path):
    controller, _root = _running_controller(settings, user_list, tmp_path)
    try:
        host, port, tls_enabled = controller.speed_test_endpoint()
        assert (host, port) == ("127.0.0.1", settings.IPv4Port)
        assert tls_enabled is False
        session = controller.create_speed_test_session()
        ftp = ftplib.FTP()
        ftp.connect(host, port, timeout=10)
        ftp.login(session.username, session.password)
        assert ftp.pwd() == "/"
        ftp.quit()

        controller.release_speed_test_session(session)
        assert controller._authorizer is not None
        assert not controller._authorizer.has_user(session.username)
        ftp = ftplib.FTP()
        ftp.connect(host, port, timeout=10)
        with pytest.raises(ftplib.error_perm):
            ftp.login(session.username, session.password)
        ftp.close()
    finally:
        controller.stop()


def test_loopback_speed_test_download_and_upload(settings, user_list, tmp_path):
    controller, _root = _running_controller(settings, user_list, tmp_path)
    try:
        download = SpeedTest.run_loopback_transfer(controller, 1, "download")
        upload = SpeedTest.run_loopback_transfer(controller, 1, "upload")
        assert download.size_bytes == 1024 * 1024
        assert upload.size_bytes == 1024 * 1024
        assert download.average_speed > 0
        assert upload.average_speed > 0
        assert controller._authorizer is not None
        assert not any(
            username.startswith("speedtest_")
            for username in controller._authorizer.user_table
        )
    finally:
        controller.stop()


def test_loopback_speed_test_with_tls(settings, user_list, tmp_path):
    root = tmp_path / "tls-served"
    root.mkdir()
    cert_path = tmp_path / "ftpServer.crt"
    key_path = tmp_path / "ftpServer.key"
    TlsCert.generate_tls_cert(cert_path, key_path)
    settings.directoryList = [str(root)]
    settings.userName = "alice"
    settings.userPassword = PasswordHash.hash_password("secret")
    settings.isReadOnly = False
    settings.IPv4Port = free_port()
    settings.IPv6Port = 0
    controller = ServerController.ServerController(
        settings, user_list, str(cert_path), str(key_path)
    )
    controller.start()
    try:
        assert controller.speed_test_endpoint()[2] is True
        result = SpeedTest.run_loopback_transfer(controller, 1, "download")
        assert result.size_bytes == 1024 * 1024
        assert result.average_speed > 0
    finally:
        controller.stop()
