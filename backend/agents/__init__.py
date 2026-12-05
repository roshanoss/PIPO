"""PIPO agents: extraction, verification and filing diffs.

The shared contracts live in <repo>/shared/schemas.py. Make the repo root importable so
`from shared.schemas import ...` works whether we run from backend/ or the repo root.
"""

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
