"""TLS certificate generation and removal."""

from __future__ import annotations

import ipaddress
import logging
import os
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

logger = logging.getLogger("ftpserver")


def has_tls_cert(cert_path: str | os.PathLike[str], key_path: str | os.PathLike[str]) -> bool:
    return os.path.isfile(cert_path) and os.path.isfile(key_path)


def _san_entries() -> list[x509.GeneralName]:
    names: list[x509.GeneralName] = [x509.DNSName("localhost")]
    host_name = socket.gethostname() or "localhost"
    if host_name != "localhost":
        try:
            names.append(x509.DNSName(host_name))
        except ValueError:
            pass
    try:
        addrs = socket.getaddrinfo(socket.gethostname(), None)
    except OSError:
        addrs = []
    seen: set[str] = set()
    for item in addrs:
        raw_ip = str(item[4][0]).split("%", 1)[0]
        if raw_ip in seen:
            continue
        seen.add(raw_ip)
        try:
            names.append(x509.IPAddress(ipaddress.ip_address(raw_ip)))
        except ValueError:
            continue
    return names


def generate_tls_cert(cert_path: str | os.PathLike[str], key_path: str | os.PathLike[str]) -> None:
    """Generate a self-signed RSA certificate suitable for explicit FTPS."""
    cert_file = Path(cert_path)
    key_file = Path(key_path)

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "ftpServer"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "JARK006"),
            x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "FtpServer"),
        ]
    )
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=3653))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName(_san_entries()), critical=False)
        .sign(key, hashes.SHA256())
    )

    key_file.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))


def remove_tls_cert(cert_path: str | os.PathLike[str], key_path: str | os.PathLike[str]) -> None:
    for path, name in [(cert_path, "证书"), (key_path, "密钥")]:
        try:
            os.remove(path)
            logger.info("已移除 TLS/SSL %s: %s", name, path)
        except FileNotFoundError:
            logger.warning("TLS/SSL %s不存在，无需移除: %s", name, path)
        except OSError as exc:
            logger.error("移除 TLS/SSL %s失败: %s", name, exc)
