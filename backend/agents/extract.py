"""LLM extraction of filing metrics via Gemini structured JSON output. The model only reads and
quotes; every returned Metric is checked by verify.verify_metric before it leaves this module."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Sequence, TypeVar

from shared.schemas import Metric, Passage, Source

from .verify import verify_metric

log = logging.getLogger(__name__)

# Benchmarked on the demo filings: flash-lite ~4.6s/batch vs hydrogen ~17s and 3.8-flash ~57s,
# with identical verified results. Override with GEMINI_MODEL in .env.
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_CONCURRENCY = 4
MAX_OUTPUT_TOKENS = 16000
MAX_BATCH_CHARS = 60_000
REQUEST_TIMEOUT_MS = 120_000
RETRY_STATUS_CODES = [429, 500, 502, 503, 504]
# Backoff 1+2+4+8+16+32s outlasts the ~33s "retry in" window Gemini sends with a free-tier 429.
RETRY_ATTEMPTS = 7
RETRY_MAX_DELAY_S = 40.0
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

PRIORITY_SECTION_RE = re.compile(r"summary|selected (consolidated )?financial|capitalization|the offering", re.I)

DEFAULT_METRIC_HINTS = [
    "revenue", "gross_profit", "net_loss", "operating_cash_flow", "key_customer_or_user_metric",
    "shares_offered", "price_range_low", "price_range_high", "shares_outstanding_post_ipo",
    "cash_and_equivalents",
]
PEER_INPUT_METRICS = ["ipo_price", "shares_outstanding_post_ipo", "cash_and_equivalents", "total_debt", "revenue"]

UNITS = ["USD", "USD_thousands", "USD_millions", "USD_billions", "USD_per_share", "shares", "percent", "count"]

RESPONSE_SCHEMA: dict[str, Any] = {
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
            },
        }
    },
    "required": ["metrics"],
}

SYSTEM_PROMPT = """You extract financial metrics from SEC filing passages for an IPO valuation tool.
Rules:
- Return JSON matching the schema: {"metrics": [...]}. Return {"metrics": []} if none are present.
- Copy numbers exactly as printed. Never add, subtract, convert, round or infer. If a number is "$412.6 million", report value 412.6 with unit USD_millions.
- For tables with a header like "(in millions)", report the printed number with the matching unit (e.g. USD_millions).
- "quote" must be a verbatim, contiguous span copied from the passage text that contains the number. Keep it short (one clause).
- "passageId" must be the id attribute of the passage the quote came from.
- A price range "between $22.00 and $25.00" is two metrics: price_range_low and price_range_high.
- Report revenue components (segments, product lines) as "<total metric>_segment:<label>", e.g. revenue_segment:subscription.
- Report a loss as a positive number under a name like net_loss.
- If the same metric appears in several passages, report each occurrence separately.
- Skip anything you are not sure about rather than guessing."""


def load_env() -> None:
    """Load <repo>/.env into os.environ without overriding variables that are already set."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    if ENV_FILE.exists():
        load_dotenv(ENV_FILE, override=False)


def model_name() -> str:
    load_env()
    return os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL


def concurrency() -> int:
    load_env()
    try:
        return max(1, int(os.environ.get("GEMINI_CONCURRENCY") or DEFAULT_CONCURRENCY))
    except ValueError:
        return DEFAULT_CONCURRENCY


def requests_per_minute() -> int:
    """GEMINI_RPM paces request starts (e.g. 14 for a 15-RPM free-tier key). 0 or unset = no pacing."""
    load_env()
    try:
        return max(0, int(os.environ.get("GEMINI_RPM") or 0))
    except ValueError:
        return 0


_pace_lock = threading.Lock()
_next_start = 0.0


def _pace() -> None:
    """Space request starts evenly across all threads when GEMINI_RPM is set."""
    global _next_start
    rpm = requests_per_minute()
    if rpm <= 0:
        return
    with _pace_lock:
        now = time.monotonic()
        start = max(now, _next_start)
        _next_start = start + 60.0 / rpm
    time.sleep(start - now)


T = TypeVar("T")
R = TypeVar("R")


def parallel_map(fn: Callable[[T], R], items: Sequence[T], max_workers: Optional[int] = None) -> list[R]:
    """Run I/O-bound calls (model requests) concurrently; results keep the input order."""
    items = list(items)
    if len(items) <= 1:
        return [fn(i) for i in items]
    with ThreadPoolExecutor(max_workers=min(max_workers or concurrency(), len(items))) as pool:
        return list(pool.map(fn, items))


def has_api_key() -> bool:
    load_env()
    return bool(os.environ.get("GEMINI_API_KEY"))


def _client(client: Any) -> Any:
    if client is not None:
        return client
    load_env()
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set. Add it to the .env file in the repo root.")
    from google import genai  # imported lazily so tests and the offline demo need no key
    from google.genai import types

    retry = types.HttpRetryOptions(attempts=RETRY_ATTEMPTS, initial_delay=1.0, max_delay=RETRY_MAX_DELAY_S,
                                   http_status_codes=RETRY_STATUS_CODES)
    return genai.Client(  # explicit api_key, so a stray GOOGLE_API_KEY can't take precedence
        api_key=api_key,
        http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS, retry_options=retry),
    )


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
    from google.genai import types

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        response_mime_type="application/json",
        response_json_schema=RESPONSE_SCHEMA,
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    return client.models.generate_content(model=model_name(), contents=prompt, config=config)


def _finish_reason(response: Any) -> str:
    candidates = getattr(response, "candidates", None) or []
    reason = getattr(candidates[0], "finish_reason", None) if candidates else None
    return str(getattr(reason, "name", reason) or "")


def _response_rows(response: Any) -> list[dict]:
    """Parse the JSON body. Blocked, truncated or malformed responses yield no rows (and a warning)."""
    reason = _finish_reason(response)
    if reason and reason not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
        log.warning("extraction batch finished with %s; its metrics are skipped", reason)
        return []
    try:
        payload = json.loads(response.text or "")
    except (ValueError, TypeError) as exc:
        log.warning("extraction batch returned invalid JSON: %s", exc)
        return []
    metrics = payload.get("metrics", []) if isinstance(payload, dict) else []
    rows = [m for m in metrics if isinstance(m, dict)]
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
        log.warning("dropping malformed row %r: %s", row, exc)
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
    """Extract metrics with Gemini, then verify each one deterministically.

    Every returned Metric has gone through verify_metric: verified ones are status 'ok',
    anything whose quote or number does not check out is 'needs_review'.
    """
    all_passages = list(passages)
    by_id = {p.id: p for p in all_passages}
    batches = batch_passages(order_passages(all_passages), max_chars)
    if max_batches is not None:
        batches = batches[:max_batches]
    llm = _client(client)
    instructions = _instructions(metric_names, entity)

    def run_batch(batch: Sequence[Passage]) -> Optional[list[dict]]:
        """Rows for one batch, or None when the request failed after its retries."""
        _pace()
        try:
            return _response_rows(_call_model(llm, f"{instructions}\n\n{_render(batch)}"))
        except Exception as exc:  # one rate-limited or failed batch must not sink the others
            log.warning("extraction batch of %d passages failed and is skipped: %s", len(batch), exc)
            return None

    results = parallel_map(run_batch, batches)
    failed = sum(rows is None for rows in results)
    if batches and failed == len(batches):
        raise RuntimeError(f"every extraction batch failed ({failed} of {len(batches)}); see the warnings above")
    metrics: dict[str, Metric] = {}
    for rows in results:
        for row in rows or []:
            metric = _row_to_metric(row, entity, by_id)
            if metric is not None:
                metrics.setdefault(metric.id, metric)
    return [verify_metric(m, all_passages) for m in metrics.values()]


def extract_peer_inputs(passages: Sequence[Passage], entity: str, *, client: Any = None) -> list[Metric]:
    """Valuation inputs from a peer's final prospectus (424B4): IPO price, post-IPO shares,
    cash, debt and trailing revenue. Verified the same way as extract_metrics."""
    return extract_metrics(passages, PEER_INPUT_METRICS, entity, client=client)
