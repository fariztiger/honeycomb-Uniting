"""Tool registry. Only tools listed here can ever be executed."""

from __future__ import annotations

from collections.abc import Mapping

from app.tools.base import ToolSpec
from app.tools.nmap import NmapTool


def build_registry(*, nmap_binary: str = "nmap") -> Mapping[str, ToolSpec]:
    tools: list[ToolSpec] = [NmapTool(binary=nmap_binary)]
    return {tool.name: tool for tool in tools}
