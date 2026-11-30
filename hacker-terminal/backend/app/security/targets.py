"""Strict parsing of operator-supplied targets.

Only four shapes are accepted: IP literal, CIDR block, DNS name and http(s) URL.
Anything else is rejected before it can reach a tool. Tools never see the raw
user string; they receive the canonical `Target.host` produced here. Because
no shell is involved, the main injection risk is *argument* injection, which
is blocked by refusing leading dashes and any character outside an allowlist.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit, urlunsplit

MAX_INPUT_LENGTH = 2048
MAX_DNS_LENGTH = 253

# Plain hosts: letters, digits, dots, colons (IPv6), hyphens, and an optional /prefix.
_HOST_CHARS = re.compile(r"[A-Za-z0-9.:\-]+(?:/\d{1,3})?")
# URLs: RFC 3986 characters only. Rules out spaces, quotes, backslashes, <>{}|^` and control chars.
_URL_CHARS = re.compile(r"[A-Za-z0-9\-._~:/?#\[\]@!$&()*+,;=%]+")
_DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_DNS_TLD = re.compile(r"[a-z]{2,63}|xn--[a-z0-9-]{1,59}")

# Ranges that are never valid scan targets, regardless of configuration.
ALWAYS_DENIED_NETWORKS = tuple(
    ipaddress.ip_network(net)
    for net in (
        "0.0.0.0/8",  # "this network" / unspecified
        "224.0.0.0/4",  # IPv4 multicast
        "240.0.0.0/4",  # reserved, includes the limited broadcast address
        "::/128",  # IPv6 unspecified
        "ff00::/8",  # IPv6 multicast
    )
)

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


class TargetError(ValueError):
    """The input is malformed or not an accepted target shape. Safe to show to the user."""


class TargetKind(StrEnum):
    IP = "ip"
    CIDR = "cidr"
    DOMAIN = "domain"
    URL = "url"


@dataclass(frozen=True)
class Target:
    kind: TargetKind
    canonical: str  # normalised user input, echoed back and written to the audit log
    host: str  # IP literal, canonical CIDR, or lowercase DNS name. This is what tools receive.
    network: IPNetwork | None  # set for IP and CIDR targets (an IP is a /32 or /128)
    url: str | None = None  # normalised URL, only for URL targets
    port: int | None = None  # explicit port from a URL, if any

    @property
    def ip(self) -> IPAddress | None:
        """The address for IP targets and URLs with an IP host; None for DNS names."""
        if self.kind is TargetKind.CIDR or self.kind is TargetKind.DOMAIN:
            return None
        try:
            return ipaddress.ip_address(self.host)
        except ValueError:
            return None


def parse_target(raw: str, *, max_cidr_hosts: int) -> Target:
    """Parse and normalise one target string. Raises TargetError on anything unexpected."""
    if not isinstance(raw, str):
        raise TargetError("Target must be a string.")
    value = raw.strip()
    if not value:
        raise TargetError("Target is empty.")
    if len(value) > MAX_INPUT_LENGTH:
        raise TargetError("Target is too long.")
    if value.startswith("-"):
        raise TargetError("Target must not start with '-'.")
    if "://" in value:
        return _parse_url(value)
    if "/" in value:
        return _parse_cidr(value, max_cidr_hosts=max_cidr_hosts)
    return _parse_host(value)


def _parse_host(value: str) -> Target:
    if not _HOST_CHARS.fullmatch(value) or "/" in value:
        raise TargetError("Target contains characters that are not allowed in a host name or IP.")
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        pass
    else:
        return Target(TargetKind.IP, str(ip), str(ip), ipaddress.ip_network(ip))
    host = normalise_domain(value)
    return Target(TargetKind.DOMAIN, host, host, None)


def _parse_cidr(value: str, *, max_cidr_hosts: int) -> Target:
    if not _HOST_CHARS.fullmatch(value):
        raise TargetError("CIDR contains characters that are not allowed.")
    try:
        network = ipaddress.ip_network(value, strict=True)
    except ValueError:
        raise TargetError("Invalid CIDR. Use the network address, e.g. 10.0.0.0/24.") from None
    if network.num_addresses > max_cidr_hosts:
        raise TargetError(f"CIDR is too large (limit {max_cidr_hosts} addresses).")
    text = str(network)
    return Target(TargetKind.CIDR, text, text, network)


def _parse_url(value: str) -> Target:
    if not _URL_CHARS.fullmatch(value):
        raise TargetError("URL contains characters that are not allowed.")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https"):
        raise TargetError("Only http:// and https:// URLs are accepted.")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise TargetError("URLs with embedded credentials are not accepted.")
    host = parts.hostname
    if not host:
        raise TargetError("URL has no host.")
    try:
        port = parts.port
    except ValueError:
        raise TargetError("URL has an invalid port.") from None

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        normalised_host = normalise_domain(host)
        network = None
        kind_host = normalised_host
    else:
        kind_host = str(ip)
        network = ipaddress.ip_network(ip)

    netloc = f"[{kind_host}]" if isinstance(network, ipaddress.IPv6Network) else kind_host
    if port is not None:
        netloc = f"{netloc}:{port}"
    url = urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))
    kind = TargetKind.URL
    return Target(kind, url, kind_host, network, url=url, port=port)


def normalise_domain(value: str) -> str:
    host = value.lower().rstrip(".")
    if not host or len(host) > MAX_DNS_LENGTH:
        raise TargetError("Host name has an invalid length.")
    labels = host.split(".")
    if len(labels) < 2 or not all(_DNS_LABEL.fullmatch(label) for label in labels):
        raise TargetError("Not a valid host name, IP address, CIDR or http(s) URL.")
    if not _DNS_TLD.fullmatch(labels[-1]):
        raise TargetError("Host name must end in a valid top-level domain.")
    return host
