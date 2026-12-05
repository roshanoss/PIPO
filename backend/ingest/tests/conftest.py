import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
for path in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if path not in sys.path:
        sys.path.insert(0, path)
