"""Runtime configuration.

Every setting is read from `HT_*` environment variables (or a `.env` file).
Secrets are never given defaults: the API refuses to start without `HT_API_TOKEN`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DENIED_NETWORKS: tuple[str, ...] = (
    "169.254.0.0/16",  # link-local, includes cloud metadata endpoints (169.254.169.254)
    "fe80::/10",  # IPv6 link-local
    "fd00:ec2::254/128",  # AWS IMDS over IPv6
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HT_", env_file=".env", extra="ignore")

    # --- Authentication -------------------------------------------------
    api_token: str = Field(min_length=32, description="Shared bearer token for REST + WebSocket.")
    allowed_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # --- Execution ------------------------------------------------------
    # "docker" is the production default: each tool runs in a throwaway container.
    # "local" runs the binary on the host with rlimits; use only on a disposable VM.
    execution_backend: Literal["docker", "local"] = "docker"
    docker_binary: str = "docker"
    docker_network: str = Field(default="bridge", pattern=r"^[A-Za-z0-9_.-]+$")
    nmap_image: str = Field(default="ht-nmap:latest", pattern=r"^[A-Za-z0-9_./:-]+$")
    max_concurrent_jobs: int = Field(default=2, ge=1, le=32)
    max_queued_jobs: int = Field(default=20, ge=1, le=1000)
    job_timeout_seconds: int = Field(default=1800, ge=30, le=86_400)
    max_output_bytes: int = Field(default=10_000_000, ge=1024)
    jobs_dir: Path = Path("./data/jobs")
    audit_log_path: Path = Path("./data/audit.jsonl")

    # --- Target policy --------------------------------------------------
    max_cidr_hosts: int = Field(default=256, ge=1, le=65_536)
    denied_networks: list[str] = Field(default_factory=lambda: list(DEFAULT_DENIED_NETWORKS))

    @field_validator("allowed_origins")
    @classmethod
    def _no_wildcard_origins(cls, value: list[str]) -> list[str]:
        if any(origin.strip() in ("*", "null") for origin in value):
            raise ValueError("allowed_origins must list explicit origins (no '*' or 'null').")
        return value

    @field_validator("denied_networks")
    @classmethod
    def _valid_networks(cls, value: list[str]) -> list[str]:
        import ipaddress

        for net in value:
            ipaddress.ip_network(net, strict=False)  # fail fast on typos
        return value

    @field_validator("jobs_dir")
    @classmethod
    def _no_colon_in_path(cls, value: Path) -> Path:
        # The job directory is bind-mounted with `-v host:/out`; a colon would break that syntax.
        if ":" in str(value):
            raise ValueError("jobs_dir must not contain ':'")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
