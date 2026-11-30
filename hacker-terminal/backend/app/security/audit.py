"""Append-only JSON-lines audit trail for every job lifecycle event.

The log records who (claimed operator label), what (tool, profile, canonical target),
under which scope, and how each job ended. It never records the API token.
Operator labels are self-declared and not authenticated.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("hacker_terminal.audit")


class AuditLog:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def path(self) -> Path:
        return self._path

    def record(self, event: str, **fields: Any) -> None:
        entry = {"ts": datetime.now(UTC).isoformat(), "event": event, **fields}
        line = json.dumps(entry, default=str, sort_keys=True)
        try:
            with self._lock:
                # Created with 0600 so other local users cannot read the scope and target history.
                fd = os.open(self._path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
        except OSError:
            # An audit failure must be visible. Log loudly, but do not leak paths to the client.
            logger.exception("failed to write audit event %s", event)
            raise
