import json
from pathlib import Path

from backend.valuation import math as valuation_math
from backend.valuation import run, sandbox

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "payload_golden.json"


def payload():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_default_runs_math_in_process(monkeypatch):
    monkeypatch.delenv("VALUATION_SANDBOX", raising=False)
    result, ran_in = run._compute(payload())
    assert ran_in == "local" and result == valuation_math.compute(payload())


def test_archil_mode_uses_the_sandbox(monkeypatch):
    monkeypatch.setenv("VALUATION_SANDBOX", "archil")
    expected = valuation_math.compute(payload())
    monkeypatch.setattr(sandbox, "run_valuation", lambda p, mode=None: expected)
    assert run._compute(payload()) == (expected, "archil")


def test_archil_failure_falls_back_to_local_and_says_so(monkeypatch):
    monkeypatch.setenv("VALUATION_SANDBOX", "archil")

    def broken(p, mode=None):
        raise sandbox.SandboxError("Sandbox is no longer accepting requests")

    monkeypatch.setattr(sandbox, "run_valuation", broken)
    result, ran_in = run._compute(payload())
    assert result == valuation_math.compute(payload())
    assert ran_in.startswith("local (Archil failed: Sandbox is no longer")


class PausedSandbox:
    def __init__(self):
        self.status = "paused"
        self.resumed = False

    def refresh(self):
        pass

    def resume(self):
        self.resumed = True
        self.status = "running"


def test_paused_sandbox_is_resumed():
    box = PausedSandbox()
    sandbox._wake(box)
    assert box.resumed


def test_wake_ignores_sandboxes_without_status():
    sandbox._wake(object())
