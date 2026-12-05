"""Load API keys from the repo-root .env or .ENV file."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
_NAMES = (".env", ".ENV")


def env_files(root: Path | None = None) -> list[Path]:
    base = root or ROOT
    found: list[Path] = []
    seen: set[Path] = set()
    for name in _NAMES:
        path = base / name
        if not path.is_file():
            continue
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        found.append(path)
    return found


def load_local_env(root: Path | None = None) -> None:
    """Load .env and .ENV. Values already set in the process stay as they are."""
    for path in env_files(root):
        load_dotenv(path, override=False)


def file_value(name: str, root: Path | None = None) -> str | None:
    """Read one key directly from .env or .ENV. None when the key is absent."""
    for path in env_files(root):
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == name:
                return value.strip().strip('"').strip("'")
    return None


def env_value(name: str, default: str = "", root: Path | None = None) -> str:
    """Process environment first, then the local env file."""
    load_local_env(root)
    if name in os.environ:
        return os.environ.get(name, "").strip()
    found = file_value(name, root)
    if found is None:
        return default
    return found
