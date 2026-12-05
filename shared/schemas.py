"""Shared contracts for PIPO. Field names are camelCase and must match shared/schemas.ts exactly."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict

Stage = Literal[
    "created",
    "ingesting",
    "peers_proposed",
    "extracting",
    "valued",
    "diffed",
    "review",
    "export_ready",
    "exported",
]
RunMode = Literal["backtest", "live"]
FormType = Literal["S-1", "S-1/A", "424B4", "10-K", "10-Q"]
MetricStatus = Literal["ok", "needs_review", "approved", "rejected"]
PeerDecision = Literal["proposed", "approved", "rejected"]
ValuationMethod = Literal["ev_revenue", "ev_ebitda", "price_book", "unsupported"]
DiffKind = Literal["changed", "tie_out_fail", "inconsistent"]
ReviewKind = Literal["peer", "metric", "diff"]
ReviewStatus = Literal["open", "resolved"]


class _Model(BaseModel):
    # Reject unknown fields so contract drift fails loudly.
    model_config = ConfigDict(extra="forbid")


class Run(_Model):
    id: str
    company: str
    cik: str
    asOf: str  # ISO date
    mode: RunMode
    stage: Stage


class Filing(_Model):
    id: str
    cik: str
    form: FormType
    filedAt: str  # ISO date
    url: str


class Passage(_Model):
    id: str
    filingId: str
    section: Optional[str] = None
    text: str
    charStart: int
    charEnd: int


class Source(_Model):
    filingId: str
    passageId: str
    quote: str  # must appear verbatim in the cited Passage.text


class Metric(_Model):
    id: str
    entity: str
    name: str
    value: float
    unit: str
    period: str
    source: Source
    verified: bool
    status: MetricStatus


class Citation(_Model):
    title: str
    url: str


class Peer(_Model):
    id: str
    company: str
    cik: str
    ipoDate: str  # ISO date
    reason: str
    citations: list[Citation]
    decision: PeerDecision


class Range(_Model):
    low: float
    median: float
    high: float


class PeerMultiple(_Model):
    peerId: str
    multiple: float
    inputs: list[Metric]


class Valuation(_Model):
    method: ValuationMethod
    unsupportedReason: Optional[str] = None
    multiples: Optional[Range] = None
    impliedPricePerShare: Optional[Range] = None
    peerMultiples: list[PeerMultiple]
    actualIpoPrice: Optional[float] = None


class DiffVersion(_Model):
    filingId: str
    value: float
    source: Source


class DiffItem(_Model):
    id: str
    metricName: str
    kind: DiffKind
    note: str
    versions: list[DiffVersion]


class ReviewItem(_Model):
    id: str
    runId: str
    kind: ReviewKind
    refId: str
    reason: str
    status: ReviewStatus
    resolvedBy: Optional[str] = None
    resolvedAt: Optional[str] = None  # ISO datetime


class RunBundle(_Model):
    """Shape of a full run snapshot, e.g. shared/fixtures/run_demo.json."""

    run: Run
    filings: list[Filing]
    passages: list[Passage]
    metrics: list[Metric]
    peers: list[Peer]
    valuation: Valuation
    diffItems: list[DiffItem]
    reviewItems: list[ReviewItem]
