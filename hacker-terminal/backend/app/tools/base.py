"""Base types for tool wrappers.

A tool wrapper turns a *validated* Target plus a *named profile* into a fixed
argv list. Users can never pass free-form flags: the API schema forbids extra
fields and the profile key must exist in the tool's allowlist.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.security.targets import Target, TargetKind


class ToolInputError(ValueError):
    """Unknown profile, or a target shape the tool does not accept."""


@dataclass(frozen=True)
class ProfileSpec:
    key: str
    label: str
    description: str
    args: tuple[str, ...]
    requires_privilege: bool = False


@dataclass(frozen=True)
class CommandPlan:
    """Arguments for the tool binary (the binary itself is added by the execution backend)."""

    args: tuple[str, ...]
    artifacts: Mapping[str, str] = field(default_factory=dict)  # logical name -> file name in job dir


class ToolSpec(ABC):
    name: str
    label: str
    binary: str
    accepted_kinds: frozenset[TargetKind]
    profiles: Mapping[str, ProfileSpec]

    def validate(self, target: Target, profile_key: str) -> ProfileSpec:
        profile = self.profiles.get(profile_key)
        if profile is None:
            raise ToolInputError(f"Unknown profile {profile_key!r} for {self.name}.")
        if target.kind not in self.accepted_kinds:
            accepted = ", ".join(sorted(k.value for k in self.accepted_kinds))
            raise ToolInputError(f"{self.label} accepts {accepted} targets, not {target.kind.value}.")
        return profile

    @abstractmethod
    def plan(self, target: Target, profile_key: str, out_dir: str) -> CommandPlan:
        """Build the argv for this run. `out_dir` is where the tool may write artifacts."""

    @abstractmethod
    def summarize(self, job_dir: Path) -> dict[str, Any] | None:
        """Parse artifacts written by the tool into a structured summary. Must not raise on bad input."""

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "accepted_targets": sorted(k.value for k in self.accepted_kinds),
            "profiles": [
                {
                    "key": p.key,
                    "label": p.label,
                    "description": p.description,
                    "requires_privilege": p.requires_privilege,
                }
                for p in self.profiles.values()
            ],
        }
