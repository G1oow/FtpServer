
import WinPlatform


def test_startup_command_for_script(monkeypatch):
    monkeypatch.setattr(WinPlatform.sys, "argv", [r"C:\Apps\FtpServer\ftpServer.py"])
    command = WinPlatform._startup_command()
    assert command.startswith('"')
    assert "--autostart" in command
    assert "ftpServer.py" in command


def test_startup_command_for_exe(monkeypatch):
    monkeypatch.setattr(WinPlatform.sys, "argv", [r"C:\Apps\FtpServer\ftpServer.exe"])
    command = WinPlatform._startup_command()
    assert command == r'"C:\Apps\FtpServer\ftpServer.exe" --autostart'


def test_set_startup_writes_registry_value(monkeypatch):
    calls = []

    class FakeKey:
        pass

    monkeypatch.setattr(WinPlatform.winreg, "OpenKey", lambda *args, **kwargs: FakeKey())
    monkeypatch.setattr(
        WinPlatform.winreg,
        "SetValueEx",
        lambda key, name, reserved, value_type, value: calls.append(
            (name, value_type, value)
        ),
    )
    monkeypatch.setattr(WinPlatform.winreg, "CloseKey", lambda key: None)
    monkeypatch.setattr(WinPlatform, "remove_legacy_shortcut", lambda: None)
    monkeypatch.setattr(
        WinPlatform, "_startup_command", lambda: '"C:\\Apps\\FtpServer.exe" --autostart'
    )

    assert WinPlatform.set_startup(True) is True
    assert calls == [
        (
            WinPlatform.VALUE_NAME,
            WinPlatform.winreg.REG_SZ,
            '"C:\\Apps\\FtpServer.exe" --autostart',
        )
    ]


def test_is_startup_enabled_returns_false_when_missing(monkeypatch):
    class FakeKey:
        pass

    monkeypatch.setattr(WinPlatform.winreg, "OpenKey", lambda *args, **kwargs: FakeKey())
    monkeypatch.setattr(
        WinPlatform.winreg,
        "QueryValueEx",
        lambda key, name: (_ for _ in ()).throw(FileNotFoundError()),
    )
    monkeypatch.setattr(WinPlatform.winreg, "CloseKey", lambda key: None)

    assert WinPlatform.is_startup_enabled() is False
