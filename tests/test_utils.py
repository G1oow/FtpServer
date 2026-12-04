import os
import sys

import pytest

import myUtils


def test_get_app_directory_normalizes_separators(monkeypatch, tmp_path):
    app_dir = tmp_path / "app"
    monkeypatch.setattr(sys, "argv", [str(app_dir / "ftpServer.py")])

    result = myUtils.getAppDirectory()

    assert result == str(app_dir).replace("\\", "/")


@pytest.mark.skipif(os.name != "nt", reason="Windows drive letters only")
def test_get_app_directory_uppercases_drive_letter(monkeypatch):
    monkeypatch.setattr(sys, "argv", [r"c:\Apps\FtpServer\ftpServer.exe"])

    assert myUtils.getAppDirectory() == "C:/Apps/FtpServer"
