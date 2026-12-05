"""Analyst decisions. Mongo is the record the next run reads. Cognee is updated when configured."""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from datetime import datetime, timezone

from backend.core.db import Store

log = logging.getLogger(__name__)

_STOP = {"inc", "corp", "corporation", "company", "ltd", "llc"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def tokens(name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", name.lower())
    return {word for word in words if len(word) >= 5 and word not in _STOP}


def matching_memory(company: str, memories: list[dict]) -> dict | None:
    mine = tokens(company)
    if not mine:
        return None
    for row in memories:
        if mine & tokens(str(row.get("company", ""))):
            return row
    return None


_COGNEE_TIMEOUT = 8


def _configured() -> bool:
    """Cognee cloud only. A key with no service URL must not start local Cognee."""
    from backend.core.envfile import env_value

    return bool(env_value("COGNEE_API_KEY") and env_value("COGNEE_SERVICE_URL"))


async def _cognee_client():
    import cognee

    client = await cognee.serve()
    return cognee if client is None else client


async def _cognee_remember(text: str) -> None:
    client = await _cognee_client()
    if hasattr(client, "remember"):
        await client.remember(text, dataset_name="pipo-peers")
        return
    await client.add(text, dataset_name="pipo-peers")
    await client.cognify(datasets=["pipo-peers"])


async def _cognee_recall(company: str) -> str:
    client = await _cognee_client()
    query = f"Why was IPO peer {company} rejected?"
    if hasattr(client, "recall"):
        result = await client.recall(query, datasets=["pipo-peers"])
    else:
        result = await client.search(query, datasets=["pipo-peers"])
    return str(result) if result else ""


async def remember_rejection(store: Store, company: str, reason: str, peer_id: str = "") -> None:
    store.remember(
        {
            "id": f"mem_{uuid.uuid4().hex[:12]}",
            "company": company,
            "reason": reason,
            "peerId": peer_id,
            "when": _now(),
        }
    )
    if not _configured():
        return
    try:
        await asyncio.wait_for(
            _cognee_remember(f"Rejected IPO peer {company} because {reason}"),
            timeout=_COGNEE_TIMEOUT,
        )
    except Exception:
        log.warning("cognee remember failed for %s", company, exc_info=True)


async def recall_rejection(store: Store, company: str) -> str:
    """Plain-language reason from a prior rejection, or an empty string."""
    local = matching_memory(company, store.memories())
    reason = str(local["reason"]) if local else ""
    if not _configured():
        return reason
    try:
        remote = await asyncio.wait_for(_cognee_recall(company), timeout=_COGNEE_TIMEOUT)
    except Exception:
        log.warning("cognee recall failed for %s", company, exc_info=True)
        return reason
    if not remote or remote in ("[]", "None"):
        return reason
    if reason and reason in remote:
        return reason
    if reason:
        return f"{reason} Cognee: {remote}"
    return remote
