import hashlib
import json
import os

import pytest

import myUtils
import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    return Settings.Settings()


def test_defaults(settings, tmp_path):
    assert settings.directoryList == [str(tmp_path)]
    assert settings.userName == "JARK006"
    assert settings.userPassword == ""
    assert settings.IPv4Port == 21
    assert settings.IPv6Port == 0
    assert settings.isGBK is True
    assert settings.isReadOnly is True
    assert settings.isAutoStartServer is False
    assert settings.permitForeignAddresses is False
    assert settings.permitPrivilegedPorts is False


def test_encry2sha256_empty_password():
    assert Settings.Settings.encry2sha256("") == ""


def test_encry2sha256_is_salted_sha256():
    expected = "ENCRY" + hashlib.sha256(
        ("p@ssw0rd" + "JARK006_FTP_SERVER_SALT").encode("utf-8")
    ).hexdigest().upper()
    assert Settings.Settings.encry2sha256("p@ssw0rd") == expected


def test_save_and_load_round_trip(settings, tmp_path):
    settings.directoryList = [str(tmp_path / "share")]
    settings.userName = "alice"
    settings.userPassword = Settings.Settings.encry2sha256("secret")
    settings.IPv4Port = 2121
    settings.IPv6Port = 2122
    settings.isGBK = False
    settings.isReadOnly = False
    settings.isAutoStartServer = True
    settings.permitForeignAddresses = True
    settings.permitPrivilegedPorts = True

    settings.save()

    assert os.path.exists(tmp_path / "FtpServer.json")
    loaded = Settings.Settings()
    assert loaded.directoryList == [str(tmp_path / "share")]
    assert loaded.userName == "alice"
    assert loaded.userPassword == Settings.Settings.encry2sha256("secret")
    assert loaded.IPv4Port == 2121
    assert loaded.IPv6Port == 2122
    assert loaded.isGBK is False
    assert loaded.isReadOnly is False
    assert loaded.isAutoStartServer is True
    assert loaded.permitForeignAddresses is True
    assert loaded.permitPrivilegedPorts is True


def test_save_limits_directory_list_to_20(settings, tmp_path):
    settings.directoryList = [f"C:/share{i}" for i in range(25)]
    settings.save()

    data = json.loads((tmp_path / "FtpServer.json").read_text(encoding="utf-8"))
    assert len(data["directoryList"]) == 20
    assert data["directoryList"][0] == "C:/share0"


def test_load_invalid_types_falls_back_to_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    (tmp_path / "FtpServer.json").write_text(
        json.dumps(
            {
                "directoryList": "not-a-list",
                "userName": 123,
                "userPassword": False,
                "IPv4Port": "21",
                "IPv6Port": "bad",
                "isGBK": 1,
                "isReadOnly": "yes",
                "isAutoStartServer": "no",
                "permitForeignAddresses": 1,
                "permitPrivilegedPorts": "yes",
            }
        ),
        encoding="utf-8",
    )

    loaded = Settings.Settings()
    assert loaded.directoryList == [str(tmp_path)]
    assert loaded.userName == "JARK006"
    assert loaded.userPassword == ""
    assert loaded.IPv4Port == 21
    assert loaded.IPv6Port == 0
    assert loaded.isGBK is True
    assert loaded.isReadOnly is True
    assert loaded.isAutoStartServer is False
    assert loaded.permitForeignAddresses is False
    assert loaded.permitPrivilegedPorts is False


def test_load_filters_invalid_directory_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    (tmp_path / "FtpServer.json").write_text(
        json.dumps({"directoryList": ["", 123, str(tmp_path / "keep")]}),
        encoding="utf-8",
    )

    loaded = Settings.Settings()
    assert loaded.directoryList == [str(tmp_path / "keep")]


def test_load_empty_directory_list_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    (tmp_path / "FtpServer.json").write_text(
        json.dumps({"directoryList": []}), encoding="utf-8"
    )

    loaded = Settings.Settings()
    assert loaded.directoryList == [str(tmp_path)]


def test_load_broken_json_keeps_defaults(settings, tmp_path):
    (tmp_path / "FtpServer.json").write_text("{not-json", encoding="utf-8")

    loaded = Settings.Settings()
    assert loaded.userName == "JARK006"
    assert loaded.IPv4Port == 21


def test_load_invalid_port_ranges_fall_back(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    (tmp_path / "FtpServer.json").write_text(
        json.dumps({"IPv4Port": 70000, "IPv6Port": -1}),
        encoding="utf-8",
    )

    loaded = Settings.Settings()
    assert loaded.IPv4Port == 21
    assert loaded.IPv6Port == 0


def test_load_legacy_config_migrates(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    monkeypatch.setattr(Settings.Settings, "CONFIG_FILENAME", "NewConfig.json")
    monkeypatch.setattr(Settings.Settings, "LEGACY_CONFIG_FILENAME", "OldConfig.json")
    (tmp_path / "OldConfig.json").write_text(
        json.dumps({"userName": "legacy-user"}), encoding="utf-8"
    )

    loaded = Settings.Settings()

    assert loaded.userName == "legacy-user"
    assert (tmp_path / "NewConfig.json").exists()
    assert json.loads((tmp_path / "NewConfig.json").read_text(encoding="utf-8"))[
        "userName"
    ] == "legacy-user"
