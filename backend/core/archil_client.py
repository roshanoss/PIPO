"""Connect to the Archil control plane with ARCHIL_API_KEY from .env or .ENV."""

from __future__ import annotations

from typing import Any

import httpx

from backend.core.envfile import env_value

_HOSTS = {
    "aws-us-east-1": "https://control.green.us-east-1.aws.prod.archil.com",
    "aws-us-west-2": "https://control.green.us-west-2.aws.prod.archil.com",
    "aws-eu-west-1": "https://control.green.eu-west-1.aws.prod.archil.com",
    "gcp-us-central1": "https://control.blue.us-central1.gcp.prod.archil.com",
}


def archil_settings() -> tuple[str, str]:
    key = env_value("ARCHIL_API_KEY")
    region = env_value("ARCHIL_REGION", "aws-us-east-1") or "aws-us-east-1"
    return key, region


def connect() -> dict[str, Any]:
    """List disks with the env API key. The key is never included in the result."""
    key, region = archil_settings()
    if not key:
        return {"connected": False, "region": region, "reason": "ARCHIL_API_KEY is not set"}
    host = _HOSTS.get(region)
    if host is None:
        return {"connected": False, "region": region, "reason": f"unsupported Archil region {region}"}
    try:
        response = httpx.get(
            f"{host}/api/disks",
            headers={"Authorization": f"Bearer {key}"},
            params={"limit": 50},
            timeout=15,
        )
    except httpx.HTTPError as exc:
        return {"connected": False, "region": region, "reason": str(exc)}
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code != 200 or not body.get("success", response.status_code == 200):
        reason = body.get("error") if isinstance(body, dict) else None
        return {
            "connected": False,
            "region": region,
            "status": response.status_code,
            "reason": reason or response.text[:200],
        }
    data = body.get("data") if isinstance(body, dict) else None
    if isinstance(data, dict):
        disks = data.get("disks") or data.get("items") or []
    elif isinstance(data, list):
        disks = data
    else:
        disks = []
    return {"connected": True, "region": region, "diskCount": len(disks)}
