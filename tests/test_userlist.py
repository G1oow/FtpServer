import csv

import pytest

import myUtils
import PasswordHash
import UserList


@pytest.fixture
def user_list(tmp_path, monkeypatch):
    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    return UserList.UserList()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("readonly", UserList.PERM_READ_ONLY),
        ("ReadOnly", UserList.PERM_READ_ONLY),
        ("只读", UserList.PERM_READ_ONLY),
        ("readwrite", UserList.PERM_READ_WRITE),
        ("ReadWrite", UserList.PERM_READ_WRITE),
        ("读写", UserList.PERM_READ_WRITE),
        ("", UserList.PERM_READ_ONLY),
        ("x", UserList.PERM_READ_ONLY),
        ("rw", "rw"),
        ("wr", "rw"),
        ("mT", "mT"),
        ("Mw", "wM"),
    ],
)
def test_perm_convert(value, expected):
    assert UserList.permConvert(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (UserList.PERM_READ_ONLY, "只读"),
        (UserList.PERM_READ_WRITE, "读写"),
        ("custom", "custom"),
    ],
)
def test_perm_translate(value, expected):
    assert UserList.permTranslate(value) == expected


def test_validate_row_rejects_too_few_columns(user_list, tmp_path):
    assert user_list.validateRow(["alice", "pw"], 1, "alice,pw") is None


def test_validate_row_rejects_missing_username_or_path(user_list, tmp_path):
    assert user_list.validateRow(["", "pw", "readonly", str(tmp_path)], 1, "") is None
    assert user_list.validateRow(["alice", "pw", "readonly", ""], 1, "") is None


def test_validate_row_rejects_non_anonymous_without_password(user_list, tmp_path):
    assert user_list.validateRow(["alice", "", "readonly", str(tmp_path)], 1, "") is None


def test_validate_row_accepts_anonymous_without_password(user_list, tmp_path):
    node = user_list.validateRow(["anonymous", "", "elr", str(tmp_path)], 1, "")
    assert node is not None
    assert node.userName == "anonymous"
    assert node.password == ""
    assert node.perm == UserList.PERM_READ_ONLY


def test_validate_row_rejects_duplicate_username(user_list, tmp_path):
    user_list.userNameSet.add("alice")
    assert user_list.validateRow(["alice", "pw", "readonly", str(tmp_path)], 1, "") is None


def test_validate_row_rejects_missing_directory(user_list, tmp_path):
    missing = tmp_path / "missing"
    assert user_list.validateRow(
        ["alice", "pw", "readonly", str(missing)], 1, ""
    ) is None


def test_validate_row_rejects_file_as_root(user_list, tmp_path):
    file_path = tmp_path / "not-a-directory.txt"
    file_path.write_text("x", encoding="utf-8")
    assert user_list.validateRow(
        ["alice", "pw", "readonly", str(file_path)], 1, ""
    ) is None


def test_validate_row_hashes_password_and_normalizes_permissions(user_list, tmp_path):
    node = user_list.validateRow(
        [" alice ", " secret ", " readwrite ", f" {tmp_path} "], 1, ""
    )
    assert node is not None
    assert node.userName == "alice"
    assert node.password.startswith("SCRYPT$")
    assert PasswordHash.verify_password("secret", node.password)
    assert node.perm == UserList.PERM_READ_WRITE
    assert node.path == str(tmp_path)


def test_load_utf8_bom_csv(user_list, tmp_path):
    root_read = tmp_path / "read"
    root_write = tmp_path / "write"
    root_read.mkdir()
    root_write.mkdir()
    csv_path = tmp_path / "FtpServerUserList.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file).writerows(
            [
                ["alice", "secret", "readonly", str(root_read)],
                ["bob", "bobpw", "readwrite", str(root_write)],
            ]
        )

    user_list.load()

    assert [item.userName for item in user_list.userList] == ["alice", "bob"]
    assert user_list.userNameSet == {"alice", "bob"}
    assert user_list.userList[0].perm == UserList.PERM_READ_ONLY
    assert user_list.userList[1].perm == UserList.PERM_READ_WRITE
    assert PasswordHash.verify_password("secret", user_list.userList[0].password)


def test_load_gbk_csv(user_list, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    csv_path = tmp_path / "FtpServerUserList.csv"
    with open(csv_path, "w", encoding="gbk", newline="") as file:
        csv.writer(file).writerows([["张三", "密码123", "只读", str(root)]])

    user_list.load()

    assert len(user_list.userList) == 1
    assert user_list.userList[0].userName == "张三"
    assert user_list.userList[0].perm == UserList.PERM_READ_ONLY
    assert PasswordHash.verify_password("密码123", user_list.userList[0].password)


def test_load_skips_invalid_and_duplicate_rows(user_list, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    csv_path = tmp_path / "FtpServerUserList.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows(
            [
                ["alice", "secret", "readonly", str(root)],
                ["alice", "other", "readwrite", str(root)],
                ["bob", "", "readwrite", str(root)],
                ["carol", "pw", "readonly", str(tmp_path / "missing")],
                ["dave", "pw", "readonly"],
            ]
        )

    user_list.load()

    assert [item.userName for item in user_list.userList] == ["alice"]


def test_load_empty_file(user_list, tmp_path):
    csv_path = tmp_path / "FtpServerUserList.csv"
    csv_path.write_text("", encoding="utf-8")

    user_list.load()

    assert user_list.isEmpty()


def test_load_missing_file(user_list):
    user_list.load()

    assert user_list.isEmpty()
