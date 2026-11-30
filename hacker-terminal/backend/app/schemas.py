"""Request models. `extra="forbid"` means clients cannot smuggle in extra fields such as raw flags."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ScopeEntry = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class JobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    profile: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    target: str = Field(min_length=1, max_length=2048)
    scope: list[ScopeEntry] = Field(min_length=1, max_length=100)
    # Must be literally `true`. Anything else (false, missing, string) is rejected by validation.
    authorization_confirmed: Literal[True]
    operator: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9 ._@-]+$")
    engagement_id: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
