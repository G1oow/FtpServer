import ftplib
import io
import ssl
import threading
from contextlib import contextmanager

import pytest
from OpenSSL import crypto

import Settings
import UserList
import myUtils
from mypyftpdlib.authorizers import DummyAuthorizer
from mypyftpdlib.handlers import FTPHandler, TLS_FTPHandler
from mypyftpdlib.servers import ThreadedFTPServer


@contextmanager
def running_server(handler):
    server = ThreadedFTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"timeout": 0.05, "blocking": True, "handle_exit": False},
        daemon=True,
    )
    thread.start()
    try:
        yield server
    finally:
        server.close_all()
        thread.join(timeout=5)
        assert not thread.is_alive(), "FTP server thread did not stop"


def make_handler(authorizer, base=FTPHandler):
    return type(
        "TestFTPHandler",
        (base,),
        {"authorizer": authorizer, "encoding": "utf8"},
    )


def make_authorizer(users):
    authorizer = DummyAuthorizer()
    for username, password, root, perm in users:
        authorizer.add_user(
            username,
            Settings.Settings.encry2sha256(password),
            str(root),
            perm=perm,
        )
    return authorizer


def write_csv(path, rows, encoding="utf-8-sig"):
    import csv

    with open(path, "w", encoding=encoding, newline="") as file:
        csv.writer(file).writerows(rows)


def make_self_signed_cert(tmp_path):
    key = crypto.PKey()
    key.generate_key(crypto.TYPE_RSA, 2048)
    cert = crypto.X509()
    cert.get_subject().CN = "localhost"
    cert.set_serial_number(1)
    cert.gmtime_adj_notBefore(0)
    cert.gmtime_adj_notAfter(24 * 60 * 60)
    cert.set_issuer(cert.get_subject())
    cert.set_pubkey(key)
    cert.sign(key, "sha256")

    cert_path = tmp_path / "ftpServer.crt"
    key_path = tmp_path / "ftpServer.key"
    cert_path.write_bytes(crypto.dump_certificate(crypto.FILETYPE_PEM, cert))
    key_path.write_bytes(crypto.dump_privatekey(crypto.FILETYPE_PEM, key))
    return cert_path, key_path


def test_plain_ftp_read_write(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (root / "hello.txt").write_text("你好 FTP", encoding="utf-8")
    authorizer = make_authorizer(
        [("alice", "secret", root, UserList.PERM_READ_WRITE)]
    )

    with running_server(make_handler(authorizer)) as server:
        host, port = server.address
        ftp = ftplib.FTP()
        ftp.connect(host, port, timeout=10)
        ftp.login("alice", "secret")

        chunks = []
        ftp.retrbinary("RETR hello.txt", chunks.append)
        assert b"".join(chunks).decode("utf-8") == "你好 FTP"

        ftp.storbinary("STOR upload.txt", io.BytesIO(b"uploaded"))
        assert (root / "upload.txt").read_bytes() == b"uploaded"

        ftp.quit()


def test_read_only_user_cannot_upload(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (root / "readme.txt").write_text("read only", encoding="utf-8")
    authorizer = make_authorizer(
        [("reader", "secret", root, UserList.PERM_READ_ONLY)]
    )

    with running_server(make_handler(authorizer)) as server:
        host, port = server.address
        ftp = ftplib.FTP()
        ftp.connect(host, port, timeout=10)
        ftp.login("reader", "secret")

        chunks = []
        ftp.retrbinary("RETR readme.txt", chunks.append)
        assert b"".join(chunks) == b"read only"

        with pytest.raises(ftplib.error_perm):
            ftp.storbinary("STOR denied.txt", io.BytesIO(b"nope"))
        assert not (root / "denied.txt").exists()

        ftp.quit()


def test_anonymous_read_only_login(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (root / "hello.txt").write_text("hello", encoding="utf-8")
    authorizer = DummyAuthorizer()
    authorizer.add_anonymous(str(root), perm=UserList.PERM_READ_ONLY)

    with running_server(make_handler(authorizer)) as server:
        host, port = server.address
        ftp = ftplib.FTP()
        ftp.connect(host, port, timeout=10)
        ftp.login()
        assert "hello.txt" in ftp.nlst()
        ftp.quit()


def test_wrong_password_is_rejected(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    authorizer = make_authorizer(
        [("alice", "secret", root, UserList.PERM_READ_ONLY)]
    )

    with running_server(make_handler(authorizer)) as server:
        host, port = server.address
        ftp = ftplib.FTP()
        ftp.connect(host, port, timeout=10)
        with pytest.raises(ftplib.error_perm):
            ftp.login("alice", "wrong-password")
        ftp.close()


def test_multi_user_csv_login_and_isolation(tmp_path, monkeypatch):
    root_alice = tmp_path / "alice-root"
    root_bob = tmp_path / "bob-root"
    root_alice.mkdir()
    root_bob.mkdir()
    (root_alice / "alice.txt").write_text("alice data", encoding="utf-8")
    (root_bob / "bob.txt").write_text("bob data", encoding="utf-8")

    monkeypatch.setattr(myUtils, "getAppDirectory", lambda: str(tmp_path))
    user_list = UserList.UserList()
    csv_path = tmp_path / "FtpServerUserList.csv"
    write_csv(
        csv_path,
        [
            ["alice", "alice-pw", "readonly", str(root_alice)],
            ["bob", "bob-pw", "readwrite", str(root_bob)],
        ],
    )
    user_list.userListCsvPath = str(csv_path)
    user_list.load()
    assert len(user_list.userList) == 2

    authorizer = DummyAuthorizer()
    for user in user_list.userList:
        authorizer.add_user(
            user.userName, user.password, user.path, perm=user.perm
        )

    with running_server(make_handler(authorizer)) as server:
        host, port = server.address

        alice = ftplib.FTP()
        alice.connect(host, port, timeout=10)
        alice.login("alice", "alice-pw")
        assert "alice.txt" in alice.nlst()
        with pytest.raises(ftplib.error_perm):
            alice.retrbinary("RETR bob.txt", lambda chunk: None)
        alice.quit()

        bob = ftplib.FTP()
        bob.connect(host, port, timeout=10)
        bob.login("bob", "bob-pw")
        assert "bob.txt" in bob.nlst()
        bob.storbinary("STOR bob-upload.txt", io.BytesIO(b"bob uploaded"))
        assert (root_bob / "bob-upload.txt").read_bytes() == b"bob uploaded"
        bob.quit()


def test_ftps_control_and_data_channel_are_encrypted(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (root / "secret.txt").write_text("encrypted payload", encoding="utf-8")
    cert_path, key_path = make_self_signed_cert(tmp_path)
    authorizer = make_authorizer(
        [("alice", "secret", root, UserList.PERM_READ_ONLY)]
    )
    handler = type(
        "TestTLSFTPHandler",
        (TLS_FTPHandler,),
        {
            "authorizer": authorizer,
            "encoding": "utf8",
            "certfile": str(cert_path),
            "keyfile": str(key_path),
            "tls_control_required": True,
            "tls_data_required": True,
            "ssl_context": None,
        },
    )

    with running_server(handler) as server:
        host, port = server.address
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

        ftp = ftplib.FTP_TLS(context=context)
        ftp.connect(host, port, timeout=10)
        ftp.login("alice", "secret")
        assert ftp.sock.cipher() is not None

        ftp.prot_p()
        chunks = []
        ftp.retrbinary("RETR secret.txt", chunks.append)
        assert b"".join(chunks) == b"encrypted payload"
        ftp.quit()
