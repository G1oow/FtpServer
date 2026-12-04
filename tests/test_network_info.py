import ipaddress
import socket

import pytest

import NetworkInfo


@pytest.mark.parametrize(
    ("ip", "expected"),
    [
        ("0.0.0.0", 0),
        ("192.168.1.10", 3232235786),
        ("255.255.255.255", 4294967295),
    ],
)
def test_ip_into_int(ip, expected):
    assert NetworkInfo.ip_into_int(ip) == expected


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
        ("127.0.0.1", True),
        ("8.8.8.8", False),
        ("172.32.0.1", False),
        ("203.0.113.10", False),
        ("1.145.0.1", False),
    ],
)
def test_is_internal_ip(ip, expected):
    assert NetworkInfo.is_internal_ip(ip) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("", 0), ("21", 21), (" 65535 ", 65535)],
)
def test_parse_port(raw, expected):
    assert NetworkInfo.parse_port(raw) == expected


@pytest.mark.parametrize("raw", ["0", "-1", "65536", "abc"])
def test_parse_port_rejects_invalid_values(raw):
    with pytest.raises(ValueError):
        NetworkInfo.parse_port(raw)


def test_get_local_network_info_builds_urls(monkeypatch):
    def fake_getaddrinfo(host, port):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 0)),
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("240e::1", 0, 0, 0)),
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("fe80::1%12", 0, 0, 0)),
        ]

    monkeypatch.setattr(NetworkInfo.socket, "getaddrinfo", fake_getaddrinfo)
    snapshot = NetworkInfo.get_local_network_info(2121, 2122)

    assert "ftp://192.168.1.10:2121" in snapshot.urls
    assert "ftp://[240e::1]:2122" in snapshot.urls
    assert "ftp://[fe80::1]:2122" in snapshot.urls
    assert snapshot.ipv4_supported is True
    assert snapshot.ipv6_supported is True
    assert "[IPv4 局域网]" in snapshot.tips
    assert "[IPv6 电信公网]" in snapshot.tips


def test_get_local_network_info_without_ports(monkeypatch):
    monkeypatch.setattr(
        NetworkInfo.socket,
        "getaddrinfo",
        lambda host, port: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 0))
        ],
    )
    snapshot = NetworkInfo.get_local_network_info(0, 0)
    assert snapshot.urls == []
    assert snapshot.ipv4_supported is False
    assert snapshot.ipv6_supported is False


def test_internal_ip_accepts_ipv6_link_local():
    assert NetworkInfo.is_internal_ip("fe80::1") is True
    assert NetworkInfo.is_internal_ip("2001:db8::1") is False
    assert ipaddress.ip_address("fe80::1").is_link_local
