import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.valuation import math as valuation_math
from backend.valuation import sandbox


def golden_payload():
    path = Path(__file__).resolve().parent / "fixtures" / "payload_golden.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_local_subprocess_matches_in_process_math():
    payload = golden_payload()
    assert sandbox.run_valuation(payload, mode="local") == valuation_math.compute(payload)


class FakeSandbox:
    def __init__(self):
        self.files = self
        self.uploads = {}

    def upload_file(self, local, remote):
        self.uploads[remote] = Path(local).read_bytes()

    def exec(self, command):
        payload = json.loads(self.uploads["/workspace/payload.json"])
        result = sandbox.run_local(payload)
        return SimpleNamespace(exit_code=0, stdout=json.dumps(result), stderr="")


class FakeArchil:
    def __init__(self):
        self.created = 0
        self.sandbox = FakeSandbox()
        self.kwargs = {}

    def create_sandbox(self, **kwargs):
        self.created += 1
        self.kwargs = kwargs
        return self.sandbox


def test_archil_path_uploads_the_same_math_and_payload():
    sandbox.reset_sandbox()
    fake = FakeArchil()
    payload = golden_payload()
    result = sandbox.run_valuation(payload, mode="archil", archil_client=fake)
    assert result == valuation_math.compute(payload)
    assert fake.created == 1
    assert fake.kwargs["base_image"] == "python:3.13"
    assert fake.kwargs["name"] == "pipo-valuation"
    assert "/workspace/math.py" in fake.sandbox.uploads
    assert b"def compute" in fake.sandbox.uploads["/workspace/math.py"]
    # A second run reuses the warm sandbox.
    assert sandbox.run_valuation(payload, mode="archil", archil_client=fake) == result
    assert fake.created == 1
    sandbox.reset_sandbox()


def test_bad_payload_surfaces_a_sandbox_error():
    with pytest.raises(sandbox.SandboxError) as caught:
        sandbox.run_valuation({"target": "not-an-object"}, mode="local")
    assert "local valuation subprocess failed" in str(caught.value)


def test_unknown_mode_is_rejected():
    with pytest.raises(sandbox.SandboxError, match="unknown VALUATION_SANDBOX"):
        sandbox.run_valuation(golden_payload(), mode="cloud")


def test_parse_stdout_ignores_guest_warnings():
    parsed = sandbox._parse_stdout('warning: something\n{"method": "unsupported"}')
    assert parsed == {"method": "unsupported"}
