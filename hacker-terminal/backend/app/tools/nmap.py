"""Nmap wrapper: port scanning and service/version detection.

Profiles are fixed argument lists. The target is the last argv element and has
already passed strict validation (it cannot start with '-').
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import defusedxml.ElementTree as ET

from app.security.targets import Target, TargetKind
from app.tools.base import CommandPlan, ProfileSpec, ToolSpec

XML_NAME = "nmap.xml"

# Ports that are rarely meant to be reachable from the internet. Findings are leads to verify, not confirmed bugs.
NOTABLE_PORTS: dict[int, tuple[str, str]] = {
    2375: ("high", "Docker remote API. Unauthenticated access means host compromise."),
    11211: ("high", "Memcached. Often exposed with no authentication."),
    6379: ("high", "Redis. Check whether AUTH is required."),
    9200: ("high", "Elasticsearch HTTP API. Check authentication and index exposure."),
    27017: ("high", "MongoDB. Check authentication."),
    23: ("high", "Telnet. Cleartext remote shell."),
    3389: ("medium", "RDP exposed. Check patch level and NLA."),
    5900: ("medium", "VNC exposed. Check authentication."),
    445: ("medium", "SMB exposed. Check signing and null sessions."),
    21: ("medium", "FTP. Cleartext. Check anonymous login."),
    3306: ("medium", "MySQL/MariaDB exposed to the network."),
    5432: ("medium", "PostgreSQL exposed to the network."),
}

PROFILES: dict[str, ProfileSpec] = {
    "quick": ProfileSpec(
        key="quick",
        label="Quick Scan",
        description="Top 100 ports, light version detection, open ports only.",
        args=("-T4", "-F", "-sV", "--version-light"),
    ),
    "top1000": ProfileSpec(
        key="top1000",
        label="Full Port Scan (Top 1000)",
        description="Nmap's top 1000 TCP ports with service/version detection.",
        args=("-T4", "--top-ports", "1000", "-sV"),
    ),
    "aggressive_os": ProfileSpec(
        key="aggressive_os",
        label="Aggressive OS Detection",
        description="OS fingerprinting, version detection, default scripts and traceroute (-A).",
        args=("-A", "-T4"),
        requires_privilege=True,
    ),
    "udp": ProfileSpec(
        key="udp",
        label="UDP Scan",
        description="Top 100 UDP ports with version detection. Slow.",
        args=("-sU", "--top-ports", "100", "-T4"),
        requires_privilege=True,
    ),
}

# Flags shared by every profile: stable output, bounded time, and no reverse-DNS lookups.
COMMON_ARGS: tuple[str, ...] = (
    "-n",
    "--open",
    "--max-retries",
    "2",
    "--host-timeout",
    "30m",
    "--stats-every",
    "15s",
)


class NmapTool(ToolSpec):
    name = "nmap"
    label = "Nmap"
    binary = "nmap"
    accepted_kinds = frozenset({TargetKind.IP, TargetKind.CIDR, TargetKind.DOMAIN, TargetKind.URL})
    profiles = PROFILES

    def __init__(self, binary: str = "nmap") -> None:
        self.binary = binary

    def plan(self, target: Target, profile_key: str, out_dir: str) -> CommandPlan:
        profile = self.validate(target, profile_key)
        host = target.host  # for URLs this is the hostname only; nmap does not take URLs
        args = (
            *profile.args,
            *COMMON_ARGS,
            "-oX",
            f"{out_dir}/{XML_NAME}",  # machine-readable results for the summary panel
            "-oN",
            "-",  # human-readable results on stdout, streamed live over WebSocket
            host,  # last, validated, never begins with '-'
        )
        return CommandPlan(args=args, artifacts={"xml": XML_NAME})

    def summarize(self, job_dir: Path) -> dict[str, Any] | None:
        xml_path = job_dir / XML_NAME
        if not xml_path.is_file():
            return None
        try:
            root = ET.parse(xml_path).getroot()
        except (ET.ParseError, OSError, ValueError):
            return {"error": "Could not parse Nmap XML output."}

        hosts: list[dict[str, Any]] = []
        notable: list[dict[str, Any]] = []
        for host in root.findall("host"):
            status = host.find("status")
            if status is None or status.get("state") != "up":
                continue
            address_node = host.find("address")
            address = address_node.get("addr", "") if address_node is not None else ""
            ports: list[dict[str, Any]] = []
            for port in host.findall("ports/port"):
                state = port.find("state")
                if state is None or state.get("state") != "open":
                    continue
                number = int(port.get("portid", "0"))
                service = port.find("service")
                entry = {
                    "port": number,
                    "protocol": port.get("protocol", ""),
                    "service": (service.get("name") if service is not None else None) or "unknown",
                    "product": (service.get("product") if service is not None else None) or None,
                    "version": (service.get("version") if service is not None else None) or None,
                }
                ports.append(entry)
                if number in NOTABLE_PORTS and entry["protocol"] == "tcp":
                    severity, reason = NOTABLE_PORTS[number]
                    notable.append({"address": address, **entry, "severity": severity, "reason": reason})
            hosts.append({"address": address, "ports": ports})

        return {
            "tool": self.name,
            "hosts_up": len(hosts),
            "open_ports": sum(len(h["ports"]) for h in hosts),
            "hosts": hosts,
            "notable": sorted(notable, key=lambda n: (n["severity"] != "high", n["port"])),
        }
