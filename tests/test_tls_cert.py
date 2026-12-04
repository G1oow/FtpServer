from cryptography import x509

import TlsCert


def test_generate_tls_cert_creates_parseable_certificate(tmp_path):
    cert_path = tmp_path / "ftpServer.crt"
    key_path = tmp_path / "ftpServer.key"

    TlsCert.generate_tls_cert(cert_path, key_path)

    assert cert_path.is_file()
    assert key_path.is_file()
    assert TlsCert.has_tls_cert(cert_path, key_path)

    certificate = x509.load_pem_x509_certificate(cert_path.read_bytes())
    assert certificate.serial_number > 0
    san = certificate.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value
    assert any(isinstance(name, x509.DNSName) and name.value == "localhost" for name in san)


def test_remove_tls_cert_removes_files(tmp_path):
    cert_path = tmp_path / "ftpServer.crt"
    key_path = tmp_path / "ftpServer.key"
    TlsCert.generate_tls_cert(cert_path, key_path)

    TlsCert.remove_tls_cert(cert_path, key_path)

    assert not cert_path.exists()
    assert not key_path.exists()
    assert not TlsCert.has_tls_cert(cert_path, key_path)
