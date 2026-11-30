"""Authorisation policy: scope matching, denylists and DNS checks.

Scope entries declared by the operator are the only thing that makes a target
allowed. Accepted entry shapes:

    10.0.0.5            single IP
    10.0.0.0/24         CIDR (a target must fall entirely inside it)
    example.com         exact host name only
    *.example.com       subdomains of example.com (NOT example.com itself)
    https://app.example.com/path   accepted; only the host is used
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit

from app.security.targets import (
    ALWAYS_DENIED_NETWORKS,
    IPNetwork,
    Target,
    TargetError,
    TargetKind,
    normalise_domain,
    parse_target,
)


class PolicyError(PermissionError):
    """The target is well-formed but not allowed (outside scope or on a denylist)."""


class ScopeKind(StrEnum):
    NETWORK = "network"
    DOMAIN = "domain"
    SUBDOMAINS = "subdomains"


@dataclass(frozen=True)
class ScopeEntry:
    raw: str
    kind: ScopeKind
    network: IPNetwork | None = None
    domain: str | None = None


def parse_scope(entries: Iterable[str]) -> tuple[ScopeEntry, ...]:
    parsed: list[ScopeEntry] = []
    for entry in entries:
        text = entry.strip()
        if not text:
            continue
        if "://" in text:
            text = urlsplit(text).hostname or ""
            if not text:
                raise TargetError(f"Scope entry {entry!r} has no host.")
        try:
            if text.startswith("*."):
                parsed.append(ScopeEntry(entry, ScopeKind.SUBDOMAINS, domain=normalise_domain(text[2:])))
            elif "/" in text:
                parsed.append(ScopeEntry(entry, ScopeKind.NETWORK, network=ipaddress.ip_network(text, strict=True)))
            else:
                try:
                    parsed.append(ScopeEntry(entry, ScopeKind.NETWORK, network=ipaddress.ip_network(text)))
                except ValueError:
                    parsed.append(ScopeEntry(entry, ScopeKind.DOMAIN, domain=normalise_domain(text)))
        except ValueError:
            raise TargetError(f"Invalid scope entry: {entry!r}.") from None
    if not parsed:
        raise TargetError("At least one scope entry is required.")
    return tuple(parsed)


def in_scope(target: Target, scope: Sequence[ScopeEntry]) -> ScopeEntry | None:
    """Return the scope entry that authorises `target`, or None."""
    if target.kind is TargetKind.DOMAIN or (target.kind is TargetKind.URL and target.ip is None):
        host = target.host
        for entry in scope:
            if entry.kind is ScopeKind.DOMAIN and host == entry.domain:
                return entry
            if entry.kind is ScopeKind.SUBDOMAINS and host.endswith("." + (entry.domain or "")):
                return entry
        return None
    # IP and CIDR targets are only matched against IP/CIDR scope entries.
    # A DNS name never authorises an IP. Resolution is not used for scope decisions.
    assert target.network is not None
    for entry in scope:
        if entry.kind is ScopeKind.NETWORK and entry.network is not None:
            if target.network.version == entry.network.version and target.network.subnet_of(entry.network):
                return entry
    return None


def check_not_denied(target: Target, denied_networks: Sequence[IPNetwork]) -> None:
    """Reject targets that overlap the always-denied ranges or the configured denylist."""
    if target.network is None:
        return
    for blocked in (*ALWAYS_DENIED_NETWORKS, *denied_networks):
        if target.network.version == blocked.version and target.network.overlaps(blocked):
            raise PolicyError(f"Target overlaps a denied range ({blocked}).")


def check_resolved_addresses(addresses: Iterable[str], denied_networks: Sequence[IPNetwork]) -> None:
    """Check DNS answers for a domain target against the denylists (mitigates DNS pointing at metadata IPs)."""
    for text in addresses:
        ip = ipaddress.ip_address(text)
        for blocked in (*ALWAYS_DENIED_NETWORKS, *denied_networks):
            if ip.version == blocked.version and ip in blocked:
                raise PolicyError("A domain resolves into a denied address range.")


def _resolve_sync(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise PolicyError("Host name does not resolve.") from None
    return sorted({info[4][0] for info in infos})


async def resolve_domain(host: str, *, denied_networks: Sequence[IPNetwork]) -> list[str]:
    addresses = await asyncio.wait_for(asyncio.to_thread(_resolve_sync, host), timeout=10)
    check_resolved_addresses(addresses, denied_networks)
    return addresses


async def authorize_target(
    raw: str,
    scope_entries: Sequence[str],
    *,
    max_cidr_hosts: int,
    denied_networks: Sequence[IPNetwork],
) -> Target:
    """Full gate: parse, denylist, scope match and (for DNS names) a resolution check.

    Raises TargetError for malformed input and PolicyError for disallowed targets.
    """
    target = parse_target(raw, max_cidr_hosts=max_cidr_hosts)
    scope = parse_scope(scope_entries)
    check_not_denied(target, denied_networks)
    if in_scope(target, scope) is None:
        raise PolicyError("Target is outside the declared scope.")
    if target.network is None:
        # Known limitation: the tool resolves again later, so DNS rebinding is only partly covered.
        await resolve_domain(target.host, denied_networks=denied_networks)
    return target
