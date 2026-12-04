import pytest
from PySide6.QtGui import QIcon

import MainWindow
import myUtils
import ServerController
import Settings
import SpeedTest
import UserList
from LogBridge import LogEmitter


@pytest.fixture
def window(tmp_path, monkeypatch, qtbot):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    monkeypatch.setattr(MainWindow.WinPlatform, "is_startup_enabled", lambda: False)
    settings = Settings.Settings()
    user_list = UserList.UserList()
    controller = ServerController.ServerController(
        settings, user_list, str(tmp_path / "ftpServer.crt"), str(tmp_path / "ftpServer.key")
    )
    main_window = MainWindow.MainWindow(
        settings,
        user_list,
        controller,
        LogEmitter(),
        QIcon(),
    )
    qtbot.addWidget(main_window)
    return main_window


def test_main_window_has_expected_controls(window):
    assert window.start_button.text() == "开启"
    assert window.stop_button.text() == "停止"
    assert window.directory_combo.isEditable()
    assert window.ipv4_port_spin.minimum() == 0
    assert window.ipv4_port_spin.maximum() == 65535
    assert window.tray_icon is not None
    assert window.status_label.text() == "服务未运行"


def test_main_window_has_monitor_tab_and_dashboard(window):
    assert window.tabs.count() == 2
    assert window.tabs.tabText(0) == "服务控制"
    assert window.tabs.tabText(1) == "传输监控"
    assert window.transfer_dashboard is not None
    assert window.speed_test_button.text() == "测速…"
    assert window.speed_test_button.isEnabled() is False
    assert window.log_view.document().maximumBlockCount() == 1000


def test_start_button_state_can_toggle(window):
    window._set_running(True)
    assert window.start_button.isEnabled() is False
    assert window.stop_button.isEnabled() is True
    assert window.speed_test_button.isEnabled() is True
    assert window.status_label.text().startswith("服务运行中")
    window._set_running(False)
    assert window.start_button.isEnabled() is True
    assert window.stop_button.isEnabled() is False
    assert window.speed_test_button.isEnabled() is False
    assert window.status_label.text() == "服务未运行"


def test_speed_test_dialog_disabled_without_running_service(window, qtbot):
    dialog = SpeedTest.SpeedTestDialog(window._controller, window)
    qtbot.addWidget(dialog)
    assert dialog.tabs.isEnabled() is False
