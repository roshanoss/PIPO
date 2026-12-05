"""LLM extraction of filing metrics via Claude tool use. The model only reads and quotes;
every returned Metric is checked by verify.verify_metric before it leaves this module."""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any, Iterable, Optional, Sequence

from shared.schemas import Metric, Passage, Source

from .verify import verify_metric

log = logging.getLogger(__name__)

MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 16000
MAX_BATCH_CHARS = 60_000
FALLBACK_BETA = "server-side-fallback-2026-07-01"

PRIORITY_SECTION_RE = re.compile(r"summary|selected (consolidated )?financial|capitalization|the offering", re.I)

DEFAULT_METRIC_HINTS = [
    "revenue", "gross_profit", "net_loss", "operating_cash_flow", "key_customer_or_user_metric",
    "shares_offered", "price_range_low", "price_range_high", "shares_outstanding_post_ipo",
    "cash_and_equivalents",
]
PEER_INPUT_METRICS = ["ipo_price", "shares_outstanding_post_ipo", "cash_and_equivalents", "total_debt", "revenue"]

UNITS = ["USD", "USD_thousands", "USD_millions", "USD_billions", "USD_per_share", "shares", "percent", "count"]

RECORD_TOOL: dict[str, Any] = {
    "name": "record_metrics",
    "description": "Record financial metrics found in the passages, each with an exact supporting quote.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "metrics": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "snake_case metric name"},
                        "value": {"type": "number", "description": "The number exactly as printed, in `unit`. No arithmetic."},
                        "unit": {"type": "string", "enum": UNITS},
                        "period": {"type": "string", "description": "e.g. FY2025, 9M2026, 2026-09-30, IPO"},
                        "quote": {"type": "string", "description": "Verbatim span from the passage containing the number"},
                        "passageId": {"type": "string"},
                    },
                    "required": ["name", "value", "unit", "period", "quote", "passageId"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["metrics"],
        "additionalProperties": False,
    },
}

SYSTEM_PROMPT = """You extract financial metrics from SEC filing passages for an IPO valuation tool.
Rules:
- Report every metric by calling the record_metrics tool. Call it once with all metrics you found; call it with an empty list if none are present.
- Copy numbers exactly as printed. Never add, subtract, convert, round or infer. If a number is "$412.6 million", report value 412.6 with unit USD_millions.
- For tables with a header like "(in millions)", report the printed number with the matching unit (e.g. USD_millions).
- "quote" must be a verbatim, contiguous span copied from the passage text that contains the number. Keep it short (one clause).
- "passageId" must be the id attribute of the passage the quote came from.
- A price range "between $22.00 and $25.00" is two metrics: price_range_low and price_range_high.
- Report revenue components (segments, product lines) as "<total metric>_segment:<label>", e.g. revenue_segment:subscription.
- Report a loss as a positive number under a name like net_loss.
- If the same metric appears in several passages, report each occurrence separately.
- Skip anything you are not sure about rather than guessing."""


def _client(client: Any) -> Any:
    if client is not None:
        return client
    import anthropic  # imported lazily so tests and offline demo need no key

    return anthropic.Anthropic()  # reads ANTHROPIC_API_KEY (or an `ant auth login` profile)


def order_passages(passages: Iterable[Passage]) -> list[Passage]:
    """Summary / Selected Financial Data / Capitalization / The Offering first, filing order otherwise."""
    items = list(passages)
    return sorted(items, key=lambda p: 0 if PRIORITY_SECTION_RE.search(p.section or "") else 1)


def batch_passages(passages: Sequence[Passage], max_chars: int = MAX_BATCH_CHARS) -> list[list[Passage]]:
    batches: list[list[Passage]] = []
    current: list[Passage] = []
    size = 0
    for p in passages:
        if current and size + len(p.text) > max_chars:
            batches.append(current)
            current, size = [], 0
        current.append(p)
        size += len(p.text)
    if current:
        batches.append(current)
    return batches


def _render(batch: Sequence[Passage]) -> str:
    return "\n\n".join(
        f'<passage id="{p.id}" section="{p.section or ""}">\n{p.text}\n</passage>' for p in batch
    )


def _instructions(metric_names: Sequence[str], entity: str) -> str:
    if metric_names:
        wanted = ", ".join(metric_names)
        return f"Entity: {entity}\nExtract these metrics (use these exact names): {wanted}."
    hints = ", ".join(DEFAULT_METRIC_HINTS)
    return (
        f"Entity: {entity}\nChoose the key metrics from the financial summary, typically: {hints}. "
        "Use those names where they fit; for the main customer or user metric use a descriptive snake_case name."
    )


def _call_model(client: Any, prompt: str) -> Any:
    request = dict(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        tools=[RECORD_TOOL],
        tool_choice={"type": "auto"},  # forced tool_choice returns 400 on claude-sonnet-5-5
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": prompt}],
    )
    try:
        # Server-side refusal fallback; sent via extra_body because SDK 0.104 has no typed param.
        return client.beta.messages.create(**request, betas=[FALLBACK_BETA], extra_body={"fallbacks": "default"})
    except Exception as exc:  # noqa: BLE001 - only the fallback opt-in is retried
        import anthropic

        if isinstance(exc, anthropic.BadRequestError) and "fallback" in str(exc).lower():
            log.warning("fallbacks rejected by API, retrying without: %s", exc)
            return client.beta.messages.create(**request)
        raise


def _tool_inputs(response: Any) -> list[dict]:
    if getattr(response, "stop_reason", None) == "refusal":
        log.warning("model refused extraction batch")
        return []
    if getattr(response, "stop_reason", None) == "max_tokens":
        log.warning("extraction batch hit max_tokens; tool input may be incomplete")
    rows: list[dict] = []
    for block in response.content:
        if getattr(block, "type", None) == "tool_use" and block.name == RECORD_TOOL["name"]:
            metrics = (block.input or {}).get("metrics", [])
            rows.extend(m for m in metrics if isinstance(m, dict))
    if not rows:
        log.info("no metrics recorded for batch")
    return rows


def _metric_id(entity: str, row: dict) -> str:
    key = "|".join(str(row.get(k, "")) for k in ("name", "period", "passageId", "quote"))
    digest = hashlib.sha1(f"{entity}|{key}".encode()).hexdigest()[:10]
    slug = re.sub(r"[^a-z0-9]+", "_", str(row.get("name", "metric")).lower()).strip("_")
    return f"met_{slug}_{digest}"


def _row_to_metric(row: dict, entity: str, by_id: dict[str, Passage]) -> Optional[Metric]:
    try:
        passage = by_id.get(str(row["passageId"]))
        return Metric(
            id=_metric_id(entity, row),
            entity=entity,
            name=str(row["name"]),
            value=float(row["value"]),
            unit=str(row["unit"]),
            period=str(row["period"]),
            source=Source(
                filingId=passage.filingId if passage else "unknown",
                passageId=str(row["passageId"]),
                quote=str(row["quote"]),
            ),
            verified=False,
            status="needs_review",
        )
    except (KeyError, TypeError, ValueError) as exc:
        log.warning("dropping malformed tool row %r: %s", row, exc)
        return None


def extract_metrics(
    passages: Sequence[Passage],
    metric_names: Sequence[str],
    entity: str,
    *,
    client: Any = None,
    max_chars: int = MAX_BATCH_CHARS,
    max_batches: Optional[int] = None,
) -> list[Metric]:
    """Extract metrics with Claude, then verify each one deterministically.

    Every returned Metric has gone through verify_metric: verified ones are status 'ok',
    anything whose quote or number does not check out is 'needs_review'.
    """
    all_passages = list(passages)
    by_id = {p.id: p for p in all_passages}
    batches = batch_passages(order_passages(all_passages), max_chars)
    if max_batches is not None:
        batches = batches[:max_batches]
    llm = _client(client)
    metrics: dict[str, Metric] = {}
    for batch in batches:
        prompt = f"{_instructions(metric_names, entity)}\n\n{_render(batch)}"
        for row in _tool_inputs(_call_model(llm, prompt)):
            metric = _row_to_metric(row, entity, by_id)
            if metric is not None:
                metrics.setdefault(metric.id, metric)
    return [verify_metric(m, all_passages) for m in metrics.values()]


def extract_peer_inputs(passages: Sequence[Passage], entity: str, *, client: Any = None) -> list[Metric]:
    """Valuation inputs from a peer's final prospectus (424B4): IPO price, post-IPO shares,
    cash, debt and trailing revenue. Verified the same way as extract_metrics."""
    return extract_metrics(passages, PEER_INPUT_METRICS, entity, client=client)
