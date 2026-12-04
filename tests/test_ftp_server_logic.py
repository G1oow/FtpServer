import sys
import types

import pytest

import Settings
from mypyftpdlib.authorizers import DummyAuthorizer
from mypyftpdlib.handlers import FTPHandler, TLS_FTPHandler


@pytest.fixture(scope="module")
def ftp_server():
    for name in ("pystray", "win32clipboard", "win32con"):
        sys.modules.setdefault(name, types.ModuleType(name))
    win32com = types.ModuleType("win32com")
    win32com_client = types.ModuleType("win32com.client")
    win32com.client = win32com_client
    sys.modules.setdefault("win32com", win32com)
    sys.modules.setdefault("win32com.client", win32com_client)

    import ftpServer as module

    return module


@pytest.mark.parametrize(
    ("ip", "expected"),
    [
        ("0.0.0.0", 0),
        ("192.168.1.10", 3232235786),
        ("255.255.255.255", 4294967295),
    ],
)
def test_ip_into_int(ftp_server, ip, expected):
    assert ftp_server.ip_into_int(ip) == expected


@pytest.mark.parametrize(
    ("ip", "expected"),
    [
        ("10.0.0.1", True),
        ("172.16.0.1", True),
        ("172.31.255.254", True),
        ("192.168.1.1", True),
        ("100.64.0.1", True),
        ("100.127.255.254", True),
        ("100.128.0.1", False),
        ("169.254.1.1", True),
        ("8.8.8.8", False),
        ("172.32.0.1", False),
        ("203.0.113.10", False),
        ("1.145.0.1", False),
    ],
)
def test_is_internal_ip(ftp_server, ip, expected):
    assert ftp_server.is_internal_ip(ip) is expected


def test_scale_uses_global_factor(ftp_server):
    original = ftp_server.scaleFactor
    try:
        ftp_server.scaleFactor = 150
        assert ftp_server.scale(100) == 150
    finally:
        ftp_server.scaleFactor = original


def test_create_plain_handler(ftp_server, tmp_path, monkeypatch):
    monkeypatch.setattr(ftp_server.myUtils, "getAppDirectory", lambda: str(tmp_path))
    ftp_server.settings = Settings.Settings()
    ftp_server.settings.isGBK = True
    authorizer = DummyAuthorizer()

    handler = ftp_server.create_server_handler(authorizer, False, "IPv4")

    assert issubclass(handler, FTPHandler)
    assert not issubclass(handler, TLS_FTPHandler)
    assert handler.authorizer is authorizer
    assert handler.encoding == "gbk"


def test_create_tls_handler(ftp_server, tmp_path, monkeypatch):
    monkeypatch.setattr(ftp_server.myUtils, "getAppDirectory", lambda: str(tmp_path))
    ftp_server.settings = Settings.Settings()
    ftp_server.settings.isGBK = False
    ftp_server.certFilePath = str(tmp_path / "ftpServer.crt")
    ftp_server.keyFilePath = str(tmp_path / "ftpServer.key")
    authorizer = DummyAuthorizer()

    handler = ftp_server.create_server_handler(authorizer, True, "IPv6")

    assert issubclass(handler, TLS_FTPHandler)
    assert handler.authorizer is authorizer
    assert handler.encoding == "utf8"
    assert handler.certfile == ftp_server.certFilePath
    assert handler.keyfile == ftp_server.keyFilePath
    assert handler.tls_control_required is True
    assert handler.tls_data_required is True
