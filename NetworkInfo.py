"""Local network enumeration and FTP URL helpers."""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass, field

TIPS_TITLE: str = (
    "若用户名空白则默认匿名访问(anonymous)，若中文乱码则需更换编码方式，"
    "若无需开启IPv6只需将其端口留空即可，IPv4同理，若需FTPS或多用户配置，"
    "请点击“帮助”按钮查看使用说明。若客户端无法连接，则需到系统防火墙允许本软件通过。\n\n"
    "本机所有IP地址："
)

_INTERNAL_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
)


@dataclass
class NetworkSnapshot:
    tips: str = ""
    urls: list[str] = field(default_factory=list)
    ipv4_supported: bool = False
    ipv6_supported: bool = False


def parse_port(raw: str) -> int:
    """Parse a UI/config port string; empty means disabled (0)."""
    text = raw.strip()
    if not text:
        return 0
    try:
        value = int(text)
    except ValueError as exc:
        raise ValueError("端口必须是整数") from exc
    if not 1 <= value <= 65535:
        raise ValueError("端口范围必须是 1 ~ 65535")
    return value


def ip_into_int(ip: str) -> int:
    return int(ipaddress.IPv4Address(ip))


def is_internal_ip(ip: str) -> bool:
    try:
        address = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if not isinstance(address, ipaddress.IPv4Address):
        return bool(address.is_link_local or address.is_loopback)
    return any(address in network for network in _INTERNAL_NETWORKS)


def _ftp_url(address: ipaddress.IPv4Address | ipaddress.IPv6Address, port: int) -> str:
    suffix = "" if port == 21 else f":{port}"
    if isinstance(address, ipaddress.IPv6Address):
        return f"ftp://[{address}]{suffix}"
    return f"ftp://{address}{suffix}"


def _local_addresses() -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        addrs = socket.getaddrinfo(socket.gethostname(), None)
    except OSError:
        addrs = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

    result: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    seen: set[str] = set()
    for item in addrs:
        raw_ip = str(item[4][0]).split("%", 1)[0]
        if raw_ip in seen:
            continue
        seen.add(raw_ip)
        try:
            result.append(ipaddress.ip_address(raw_ip))
        except ValueError:
            continue
    return result


def get_local_network_info(ipv4_port: int, ipv6_port: int) -> NetworkSnapshot:
    ipv4_urls: list[str] = []
    ipv6_urls: list[str] = []
    ipv4_lines: list[str] = []
    ipv6_lines: list[str] = []

    for address in _local_addresses():
        if isinstance(address, ipaddress.IPv4Address) and ipv4_port > 0:
            url = _ftp_url(address, ipv4_port)
            ipv4_urls.append(url)
            if is_internal_ip(str(address)):
                ipv4_lines.append(f"\n[IPv4 局域网] {url}")
            elif str(address).startswith(("198.18.", "28.0.0.")):
                ipv4_lines.append(f"\n[IPv4 TUN代理] {url}")
            else:
                ipv4_lines.append(f"\n[IPv4 公网] {url}")
        elif isinstance(address, ipaddress.IPv6Address) and ipv6_port > 0:
            url = _ftp_url(address, ipv6_port)
            ipv6_urls.append(url)
            text = str(address)
            if address.is_link_local or address.is_loopback:
                ipv6_lines.append(f"\n[IPv6 局域网] {url}")
            elif text.startswith("240e"):
                ipv6_lines.append(f"\n[IPv6 电信公网] {url}")
            elif text.startswith("2408"):
                ipv6_lines.append(f"\n[IPv6 联通公网] {url}")
            elif text.startswith("2409"):
                ipv6_lines.append(f"\n[IPv6 移动公网] {url}")
            else:
                ipv6_lines.append(f"\n[IPv6 公网] {url}")

    urls = ipv4_urls + ipv6_urls
    tips = TIPS_TITLE + "".join(ipv4_lines + ipv6_lines)
    return NetworkSnapshot(
        tips=tips,
        urls=urls,
        ipv4_supported=bool(ipv4_urls),
        ipv6_supported=bool(ipv6_urls),
    )
