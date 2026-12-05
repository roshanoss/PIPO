import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND = REPO_ROOT / "backend"
for p in (str(REPO_ROOT), str(BACKEND)):
    if p not in sys.path:
        sys.path.insert(0, p)

from shared.schemas import RunBundle  # noqa: E402

FIXTURE = REPO_ROOT / "shared" / "fixtures" / "run_demo.json"


@pytest.fixture
def bundle() -> RunBundle:
    return RunBundle.model_validate(json.loads(FIXTURE.read_text(encoding="utf-8")))
