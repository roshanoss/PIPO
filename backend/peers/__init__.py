"""PIPO peers: discover recently IPO'd comparables from EDGAR 424B4 filings."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from .discover import (  # noqa: E402,F401
    PeerDiscoveryError,
    discover_peers,
    rank_candidates,
    select_method_hint,
)

__all__ = [
    "PeerDiscoveryError",
    "discover_peers",
    "rank_candidates",
    "select_method_hint",
]
