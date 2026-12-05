from __future__ import annotations

from typing import Optional

from shared.schemas import Citation, Metric, Peer, Source


def metric(
    name: str,
    value: float,
    unit: str = "USD_millions",
    period: str = "FY2025",
    *,
    entity: str = "Target",
    verified: bool = True,
    status: str = "ok",
    mid: Optional[str] = None,
    quote: str = "source quote",
) -> Metric:
    suffix = mid or f"{entity}-{name}-{period}-{int(verified)}-{status}"
    return Metric(
        id=f"m-{suffix}",
        entity=entity,
        name=name,
        value=value,
        unit=unit,
        period=period,
        source=Source(filingId="filing-1", passageId="passage-1", quote=quote),
        verified=verified,
        status=status,
    )


def make_peer(peer_id: str = "peer_a", company: Optional[str] = None, cik: str = "0000000001") -> Peer:
    return Peer(
        id=peer_id,
        company=company or f"{peer_id} Software, Inc.",
        cik=cik,
        ipoDate="2024-01-01",
        reason="Same SIC code and a recent IPO.",
        citations=[Citation(title="Form 424B4", url="https://www.sec.gov/Archives/edgar/data/1/x.htm")],
        decision="proposed",
    )
