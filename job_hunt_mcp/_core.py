"""Resolve the standalone SQLite DB path for job-hunt-mcp."""
from __future__ import annotations

import os
from pathlib import Path


def resolve_db_path(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get("JOB_HUNT_DB")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".job-hunt-mcp" / "memory.db"
