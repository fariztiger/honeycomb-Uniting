from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

from app.config import Settings
from app.main import create_app
from app.runner.backends import LocalBackend, LocalLimits

TOKEN = "t" * 40
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fake_nmap(tmp_path: Path) -> str:
    """Install the fake nmap as an executable with an absolute interpreter path."""
    script = tmp_path / "bin" / "nmap"
    script.parent.mkdir()
    body = (FIXTURES / "fake_nmap.py").read_text(encoding="utf-8")
    script.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return str(script)


@pytest.fixture
def make_settings(tmp_path: Path):
    def _make(**overrides) -> Settings:
        values = dict(
            api_token=TOKEN,
            jobs_dir=tmp_path / "jobs",
            audit_log_path=tmp_path / "audit.jsonl",
            execution_backend="local",
            max_concurrent_jobs=2,
        )
        values.update(overrides)
        return Settings(**values)  # type: ignore[arg-type]

    return _make


@pytest.fixture
def local_backend() -> LocalBackend:
    return LocalBackend(LocalLimits(cpu_seconds=60))


@pytest.fixture
def app_factory(make_settings, fake_nmap, local_backend):
    def _factory(**overrides):
        return create_app(make_settings(**overrides), backend=local_backend, nmap_binary=fake_nmap)

    return _factory


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


__all__ = ["TOKEN", "os"]
