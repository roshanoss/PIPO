"""Run ``math.py`` inside an Archil microVM, or locally in a subprocess.

The demonstration claim is that the arithmetic executes outside the LLM and outside the
API process. Both paths below execute the *same* file; neither imports the math.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

MATH_PATH = Path(__file__).resolve().parent / "math.py"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TIMEOUT = 60
SANDBOX_NAME = "pipo-valuation"
_SANDBOX: Any = None


class SandboxError(RuntimeError):
    """The isolated valuation run failed; the message is safe to surface."""


def _parse_stdout(stdout: str) -> dict[str, Any]:
    text = (stdout or "").strip()
    if not text:
        raise SandboxError("valuation sandbox returned no output")
    try:
        payload = json.loads(text)
    except ValueError:
        # Warnings from the guest can precede the JSON body; take the last JSON object.
        lines = [line for line in text.splitlines() if line.strip().startswith("{")]
        if not lines:
            raise SandboxError(f"valuation sandbox returned non-JSON output: {text[:300]}")
        payload = json.loads("\n".join(lines))
    if not isinstance(payload, dict) or "method" not in payload:
        raise SandboxError("valuation sandbox output is not a valuation result")
    return payload


def run_local(payload: dict[str, Any], *, timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Execute math.py with the current interpreter in a separate process."""
    with tempfile.TemporaryDirectory(prefix="pipo-valuation-") as directory:
        payload_path = Path(directory) / "payload.json"
        payload_path.write_text(json.dumps(payload), encoding="utf-8")
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + environment.get("PYTHONPATH", "")
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        completed = subprocess.run(
            [sys.executable, str(MATH_PATH), str(payload_path)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            env=environment,
        )
    if completed.returncode != 0:
        raise SandboxError(
            f"local valuation subprocess failed ({completed.returncode}): "
            f"{completed.stderr.strip()[:500]}"
        )
    return _parse_stdout(completed.stdout)


def _get_sandbox(archil_client: Any) -> Any:
    global _SANDBOX
    if _SANDBOX is not None:
        return _SANDBOX
    try:
        create = getattr(archil_client, "create_sandbox")
    except AttributeError as exc:  # pragma: no cover - defensive
        raise SandboxError("Archil client exposes no create_sandbox") from exc
    try:
        _SANDBOX = create(
            name=SANDBOX_NAME,
            base_image="python:3.13",
            vcpu_count=1,
            mem_size_mib=1024,
            idle_ttl_seconds=3600,
        )
    except Exception as exc:  # noqa: BLE001 - surface a plain reason
        # A warm sandbox survives process restarts; reuse it instead of failing.
        try:
            existing = list(getattr(archil_client, "list_sandboxes")(name=SANDBOX_NAME))  # type: ignore[misc]
        except Exception:
            existing = []
        if not existing:
            raise SandboxError(f"could not create the Archil sandbox: {exc}") from exc
        _SANDBOX = existing[0]
    return _SANDBOX


def _wake(sandbox: Any) -> None:
    """A reused sandbox pauses after idle_ttl_seconds; uploads fail until it resumes."""
    refresh = getattr(sandbox, "refresh", None)
    if callable(refresh):
        refresh()
    if str(getattr(sandbox, "status", "")).lower() == "paused":
        sandbox.resume()


def reset_sandbox() -> None:
    global _SANDBOX
    _SANDBOX = None


def run_archil(
    payload: dict[str, Any],
    *,
    archil_client: Optional[Any] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Upload math.py plus the payload and execute them in the microVM."""
    if archil_client is None:
        try:
            import archil as archil_client  # type: ignore[no-redef]
        except ImportError as exc:
            raise SandboxError(
                "archil is not installed; use VALUATION_SANDBOX=local or install archil"
            ) from exc
    sandbox = _get_sandbox(archil_client)
    try:
        _wake(sandbox)
        sandbox.files.upload_file(str(MATH_PATH), "/tmp/pipo_math.py")
        with tempfile.TemporaryDirectory(prefix="pipo-archil-") as directory:
            payload_path = Path(directory) / "payload.json"
            payload_path.write_text(json.dumps(payload), encoding="utf-8")
            sandbox.files.upload_file(str(payload_path), "/tmp/pipo_payload.json")
        result = sandbox.exec("python3 /tmp/pipo_math.py /tmp/pipo_payload.json")
    except SandboxError:
        raise
    except Exception as exc:  # noqa: BLE001 - surface a plain reason
        reset_sandbox()
        raise SandboxError(f"Archil valuation run failed: {exc}") from exc

    exit_code = getattr(result, "exit_code", 0)
    stdout = getattr(result, "stdout", result if isinstance(result, str) else "")
    stderr = getattr(result, "stderr", "")
    if exit_code not in (0, None):
        raise SandboxError(
            f"Archil valuation exited {exit_code}: {str(stderr).strip()[:500]}"
        )
    return _parse_stdout(str(stdout))


def run_valuation(
    payload: dict[str, Any],
    *,
    mode: Optional[str] = None,
    archil_client: Optional[Any] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """``mode`` is ``local`` or ``archil``; defaults to ``VALUATION_SANDBOX``."""
    selected = (mode or os.environ.get("VALUATION_SANDBOX") or "local").strip().lower()
    if selected == "local":
        return run_local(payload, timeout=timeout)
    if selected == "archil":
        return run_archil(payload, archil_client=archil_client, timeout=timeout)
    raise SandboxError(f"unknown VALUATION_SANDBOX mode {selected!r}")


__all__ = [
    "SandboxError",
    "reset_sandbox",
    "run_archil",
    "run_local",
    "run_valuation",
]
