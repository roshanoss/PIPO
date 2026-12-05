"""PIPO valuation: pure Python peer-multiple math and its sandbox wrapper."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from .inputs import (  # noqa: E402,F401
    InputError,
    PeerInput,
    TargetInput,
    build_peer_inputs,
    build_peer_set,
    build_target_input,
    try_build_target_input,
)
from .run import (  # noqa: E402,F401
    unsupported_valuation,
    value,
    value_from_metrics,
    value_with_diagnostics,
)
from .sandbox import SandboxError, run_valuation  # noqa: E402,F401

__all__ = [
    "InputError",
    "PeerInput",
    "SandboxError",
    "TargetInput",
    "build_peer_inputs",
    "build_peer_set",
    "build_target_input",
    "run_valuation",
    "try_build_target_input",
    "unsupported_valuation",
    "value",
    "value_from_metrics",
    "value_with_diagnostics",
]
