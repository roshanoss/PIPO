"""Filing HTML -> canonical text -> stable Passage records.

Design rules that the rest of PIPO depends on:

* ``Passage.text`` is exactly ``canonical[charStart:charEnd]``.
* Passage ids are deterministic: ``<accession>-p0001``.
* Section headings survive so extraction and tie-out checks can tell a summary from
  the financial statements.
* The canonical text and the passage manifest are cached on disk, so a demo re-run is
  fast and ``GET /passages/:id`` works after a process restart.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Sequence

from bs4 import BeautifulSoup
from bs4.element import Comment, Tag
from shared.schemas import Filing, Passage

from . import edgar
from ._http import EdgarError, HttpFetcher
from .normalize import normalize_ws

DEFAULT_CACHE_DIR = Path(__file__).resolve().parent / ".cache" / "edgar"
CHUNK_CHARS = 1200
CHUNK_OVERLAP = 150
MIN_CHUNK = 200
MAX_SECTION_CHARS = 160

DROP_TAGS = (
    "script",
    "style",
    "head",
    "noscript",
    "svg",
    "ix:header",
    "ix:hidden",
)
HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")
BOLD_TAGS = ("b", "strong", "div", "p", "span")

SECTION_RE = re.compile(
    r"^(prospectus summary|summary(?: consolidated)? financial data|"
    r"selected(?: consolidated)? financial data|capitalization|the offering|"
    r"risk factors|management'?s discussion|business|use of proceeds|"
    r"dividend policy|executive compensation|principal stockholders|"
    r"description of capital stock|underwriting|financial statements|"
    r"notes to (?:the )?(?:consolidated )?financial statements|"
    r"item\s+\d+[a-z]?\.?|part\s+[ivx]+)",
    re.IGNORECASE,
)
PRIORITY_SECTION_RE = re.compile(
    r"prospectus summary|summary(?: consolidated)? financial|"
    r"selected(?: consolidated)? financial|capitalization|the offering|cover",
    re.IGNORECASE,
)
# Real prospectuses bury these in tables rather than clean section headings.
STRONG_METRIC_HINTS = (
    r"initial public offering price",
    r"to be outstanding after this offering",
    r"total class a, class b, and class c common stock",
    r"cash and cash equivalents",
    r"total debt",
    r"total revenue|total net revenue",
)
METRIC_HINT_RE = re.compile("|".join(STRONG_METRIC_HINTS), re.IGNORECASE)
BALANCE_SHEET_RE = re.compile(
    r"(?:condensed\s+)?(?:consolidated\s+)?balance\s+sheets?|"
    r"statements?\s+of\s+financial\s+position",
    re.IGNORECASE,
)


@dataclass
class SectionSpan:
    name: Optional[str]
    start: int
    end: Optional[int] = None


class IngestResult(tuple):
    """Ingest diagnostics plus ``(filings, passages)`` for legacy callers.

    The named attributes are the public contract; indexing and unpacking let the
    existing orchestrator consume the same result without a second ingest.
    """

    def __new__(
        cls,
        ok: bool,
        company: dict[str, Any],
        filings: list[Filing],
        passages: list[Passage],
        warnings: Optional[list[str]] = None,
        reason: Optional[str] = None,
    ) -> "IngestResult":
        instance = super().__new__(cls, (list(filings), list(passages)))
        instance.ok = ok
        instance.company = company
        instance.filings = list(filings)
        instance.passages = list(passages)
        instance.warnings = list(warnings or [])
        instance.reason = reason
        return instance

    def __bool__(self) -> bool:
        return self.ok


# ---------------------------------------------------------------------------
# text canonicalization


def _clean_line(value: str) -> str:
    text = html_lib.unescape(value or "")
    text = (
        text.replace("\xa0", " ")
        .replace("\u200b", "")
        .replace("\ufeff", "")
        .replace("\u2028", " ")
        .replace("\u2029", " ")
    )
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return text.strip()


def _letters(text: str) -> list[str]:
    return [char for char in text if char.isalpha()]


def _is_section_heading(text: str) -> bool:
    return bool(SECTION_RE.match(text.strip(" :")))


def _plausible_heading(text: str) -> bool:
    if not text or len(text) < 3 or len(text) > MAX_SECTION_CHARS:
        return False
    letters = _letters(text)
    if len(letters) < 3:
        return False
    if _is_section_heading(text):
        return True
    if len(text.split()) > 12:
        return False
    if text.endswith((".", ",", ";", ":")) and len(text.split()) > 2:
        return False
    upper = sum(1 for char in letters if char.isupper()) / len(letters)
    return upper >= 0.8


def _collect_headings(soup: BeautifulSoup) -> set[str]:
    headings: set[str] = set()

    def add(text: str) -> None:
        cleaned = _clean_line(text)
        if cleaned and _plausible_heading(cleaned):
            headings.add(cleaned)

    for tag in soup.find_all(list(HEADING_TAGS)):
        add(tag.get_text(" ", strip=True))

    for tag in soup.find_all(list(BOLD_TAGS)):
        style = str(tag.get("style") or "").replace(" ", "").lower()
        bold = tag.name in ("b", "strong") or "font-weight:bold" in style or "font-weight:700" in style
        if not bold:
            continue
        own = _clean_line(tag.get_text(" ", strip=True))
        if not own or len(own) > MAX_SECTION_CHARS:
            continue
        parent = tag.parent
        parent_text = _clean_line(parent.get_text(" ", strip=True)) if isinstance(parent, Tag) else ""
        # A bold phrase inside a sentence is emphasis, not a heading.
        if (
            parent_text
            and len(own) < 0.35 * len(parent_text)
            and not _is_section_heading(own)
        ):
            continue
        add(own)
    return headings


def _collect_lines(soup: BeautifulSoup, headings: set[str]) -> list[tuple[str, bool]]:
    lines: list[tuple[str, bool]] = []
    for raw in soup.get_text("\n").split("\n"):
        text = _clean_line(raw)
        if not text:
            continue
        if re.fullmatch(r"\d{1,3}", text):
            continue
        if text.casefold() in {"table of contents", "table of contents index"}:
            continue
        heading = text in headings
        if not heading and len(text) <= 100:
            heading = _is_section_heading(text) or _plausible_heading(text)
        lines.append((text, heading))
    return lines


def _should_join(previous: str, following: str) -> bool:
    if not previous:
        return True
    if len(previous) >= 700:
        return False
    if previous[-1] in ".!?:;\"”’)]":
        return False
    if following[:2] in {"• ", "● ", "▪ ", "– "}:
        return False
    if re.match(r"^(\(?\d+\)?|[A-Za-z])[.)]\s", following):
        return False
    if len(following) < 40 and _plausible_heading(following):
        return False
    return True


def _merge_lines(lines: Sequence[tuple[str, bool]]) -> list[tuple[str, bool]]:
    paragraphs: list[tuple[str, bool]] = []
    buffer = ""

    def flush() -> None:
        nonlocal buffer
        if buffer.strip():
            paragraphs.append((buffer.strip(), False))
        buffer = ""

    for text, is_heading in lines:
        if is_heading:
            flush()
            paragraphs.append((text, True))
            continue
        if not buffer:
            buffer = text
        elif _should_join(buffer, text):
            buffer = f"{buffer} {text}"
        else:
            flush()
            buffer = text
    flush()
    return paragraphs


def _section_name(text: str) -> str:
    name = re.sub(r"\s+", " ", text).strip(" :")
    name = re.sub(r"\s+\d{1,3}$", "", name)
    return name[:MAX_SECTION_CHARS]


def canonicalize_html(html: str) -> tuple[str, list[SectionSpan]]:
    """Return canonical text plus the section span that owns each character."""
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:  # pragma: no cover - lxml is installed, fall back for odd documents
        soup = BeautifulSoup(html, "html.parser")

    for tag in soup.find_all(list(DROP_TAGS)):
        tag.decompose()
    for comment in soup.find_all(string=lambda node: isinstance(node, Comment)):
        comment.extract()
    for tag in soup.find_all(style=True):
        style = str(tag.get("style") or "").replace(" ", "").lower()
        if "display:none" in style or "visibility:hidden" in style:
            tag.decompose()

    headings = _collect_headings(soup)
    paragraphs = _merge_lines(_collect_lines(soup, headings))

    parts: list[str] = []
    spans: list[SectionSpan] = []
    current: Optional[SectionSpan] = None
    offset = 0
    for text, is_heading in paragraphs:
        if is_heading:
            if current is not None:
                current.end = offset
            current = SectionSpan(name=_section_name(text), start=offset)
            spans.append(current)
        elif current is None:
            current = SectionSpan(name=None, start=0)
            spans.append(current)
        parts.append(text)
        offset += len(text) + 2

    canonical = "\n\n".join(parts)
    if current is not None:
        current.end = len(canonical)
    return canonical, spans


# ---------------------------------------------------------------------------
# chunking


def _sentence_cut(text: str, start: int, hard_end: int) -> int:
    window_start = max(start + MIN_CHUNK, hard_end - 260)
    best = -1
    for match in re.finditer(r"[.!?][\"'”’)]?\s", text[window_start:hard_end]):
        best = window_start + match.end()
    if best > 0:
        return best
    space = text.rfind(" ", window_start, hard_end)
    return space if space > window_start else hard_end


def _next_start(text: str, start: int, limit: int) -> int:
    boundary = text.find(" ", start, min(len(text), start + 200))
    if boundary < 0:
        return min(start, limit)
    return boundary + 1


def chunk_spans(
    canonical: str, spans: Sequence[SectionSpan], filing_id: str
) -> list[Passage]:
    passages: list[Passage] = []
    sequence = 0
    for span in spans:
        span_start = max(0, span.start)
        span_end = min(len(canonical), span.end if span.end is not None else len(canonical))
        if span_end <= span_start:
            continue
        position = span_start
        while position < span_end:
            hard_end = min(position + CHUNK_CHARS, span_end)
            if hard_end < span_end:
                cut = _sentence_cut(canonical, position, hard_end)
                if cut > position + MIN_CHUNK:
                    hard_end = cut
            raw = canonical[position:hard_end]
            leading = len(raw) - len(raw.lstrip())
            trailing = len(raw) - len(raw.rstrip())
            start = position + leading
            end = hard_end - trailing
            if end > start:
                passages.append(
                    Passage(
                        id=f"{filing_id}-p{sequence:04d}",
                        filingId=filing_id,
                        section=span.name,
                        text=canonical[start:end],
                        charStart=start,
                        charEnd=end,
                    )
                )
                sequence += 1
            if hard_end >= span_end:
                break
            position = _next_start(canonical, max(hard_end - CHUNK_OVERLAP, position + 1), span_end)
            if position <= span_start:
                position = span_start + 1
    return passages


# ---------------------------------------------------------------------------
# disk cache


def cache_root(root: Optional[Path | str] = None) -> Path:
    return Path(root or os.environ.get("PIPO_CACHE_DIR") or DEFAULT_CACHE_DIR)


def _document_dir(filing: Filing, root: Optional[Path | str] = None) -> Path:
    return cache_root(root) / "docs" / filing.cik / filing.id


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def save_filing(
    filing: Filing,
    canonical: str,
    passages: Sequence[Passage],
    *,
    root: Optional[Path | str] = None,
) -> None:
    directory = _document_dir(filing, root)
    manifest = {
        "filing": filing.model_dump(),
        "canonicalSha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "passages": [passage.model_dump() for passage in passages],
    }
    _atomic_write(directory / "text.txt", canonical.encode("utf-8"))
    _atomic_write(
        directory / "passages.json",
        json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8"),
    )


def load_filing(
    filing: Filing, *, root: Optional[Path | str] = None
) -> Optional[tuple[str, list[Passage]]]:
    directory = _document_dir(filing, root)
    manifest_path = directory / "passages.json"
    text_path = directory / "text.txt"
    if not manifest_path.exists() or not text_path.exists():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        canonical = text_path.read_text(encoding="utf-8")
        if manifest.get("canonicalSha256") != hashlib.sha256(canonical.encode("utf-8")).hexdigest():
            return None
        raw_passages = manifest.get("passages") or []
        passages = [Passage.model_validate(item) for item in raw_passages]
    except (OSError, ValueError, TypeError):
        return None
    for passage in passages:
        if passage.filingId != filing.id:
            return None
        if passage.charEnd - passage.charStart != len(passage.text):
            return None
        if not (0 <= passage.charStart <= passage.charEnd <= len(canonical)):
            return None
        if passage.text != canonical[passage.charStart : passage.charEnd]:
            return None
    return canonical, passages


def load_canonical(filing: Filing, *, root: Optional[Path | str] = None) -> Optional[str]:
    loaded = load_filing(filing, root=root)
    return loaded[0] if loaded else None


def ingest_filings(
    cik: str,
    forms: Sequence[str] = edgar.TARGET_FORMS,
    before: Optional[str] = None,
    *,
    fetcher: Optional[HttpFetcher] = None,
    refresh: bool = False,
) -> list[Filing]:
    """The plan's public filing-list seam: list a CIK's target forms before a date."""
    return edgar.list_filings(cik, forms=forms, before=before, fetcher=fetcher, refresh=refresh)


def ingest_filing(
    filing: Filing,
    *,
    fetcher: Optional[HttpFetcher] = None,
    refresh: bool = False,
    root: Optional[Path | str] = None,
) -> list[Passage]:
    """Download (or reuse) one filing and return its passages."""
    if not refresh:
        cached = load_filing(filing, root=root)
        if cached is not None:
            return cached[1]
    fetcher = fetcher or HttpFetcher()
    html = fetcher.get_text(filing.url, refresh=refresh)
    canonical, spans = canonicalize_html(html)
    passages = chunk_spans(canonical, spans, filing.id)
    if not passages:
        raise EdgarError(f"no text extracted from {filing.form} {filing.id}")
    save_filing(filing, canonical, passages, root=root)
    return passages


def get_passage(passage_id: str, *, root: Optional[Path | str] = None) -> Optional[Passage]:
    """Look up a passage from the on-disk manifests by its deterministic id."""
    accession, separator, _ = passage_id.rpartition("-p")
    if not separator or not accession:
        return None
    base = cache_root(root) / "docs"
    if not base.exists():
        return None
    for manifest_path in base.glob(f"*/{accession}/passages.json"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            text_path = manifest_path.with_name("text.txt")
            canonical = text_path.read_text(encoding="utf-8")
            if manifest.get("canonicalSha256") != hashlib.sha256(canonical.encode("utf-8")).hexdigest():
                continue
            for item in manifest.get("passages") or []:
                if item.get("id") != passage_id:
                    continue
                passage = Passage.model_validate(item)
                if passage.filingId != accession:
                    continue
                if passage.charEnd - passage.charStart != len(passage.text):
                    continue
                if not (0 <= passage.charStart <= passage.charEnd <= len(canonical)):
                    continue
                if passage.text != canonical[passage.charStart : passage.charEnd]:
                    continue
                return passage
        except (OSError, ValueError, TypeError):
            continue
    return None


# ---------------------------------------------------------------------------
# public ingest entry points


def cover_and_summary_passages(
    passages: Sequence[Passage], max_chars: int = 60_000
) -> list[Passage]:
    """Cheap prefilter for peer extraction: cover page + summary/offering/capitalization.

    Keeps the passages in document order and never invents or truncates text, so every
    quote still traces back to its passage.
    """
    ordered = sorted(passages, key=lambda passage: passage.charStart)
    selected: list[Passage] = []
    seen: set[str] = set()
    total = 0

    def add(passage: Passage) -> None:
        nonlocal total
        if passage.id in seen:
            return
        if total + len(passage.text) > max_chars:
            return
        selected.append(passage)
        seen.add(passage.id)
        total += len(passage.text)

    # Balance sheets are often deep in the document and label the line simply "Cash".
    # Reserve room for the statement and its rows before the large cover passages.
    by_filing: dict[str, list[Passage]] = {}
    for passage in ordered:
        by_filing.setdefault(passage.filingId, []).append(passage)
    for filing_passages in by_filing.values():
        windows: list[tuple[int, int]] = []
        for index, passage in enumerate(filing_passages):
            if not (
                BALANCE_SHEET_RE.search(passage.text)
                and re.search(r"\bassets\b|\bcurrent assets\b", passage.text, re.I)
            ):
                continue
            window_text = " ".join(p.text for p in filing_passages[index : index + 8])
            score = 0
            if re.search(r"\bcash\b", window_text, re.I):
                score += 2
            if re.search(r"\d", window_text):
                score += 1
            if re.search(r"\b(?:total )?current assets\b", window_text, re.I):
                score += 1
            windows.append((score, index))
        for _, index in sorted(windows, reverse=True)[:3]:
            for following in filing_passages[index : index + 8]:
                add(following)
    for filing_passages in by_filing.values():
        for passage in filing_passages[:3]:
            add(passage)
    # The cover and offering table carry IPO price and post-IPO share counts; the
    # balance sheet carries cash and debt. Prefer a couple of passages per hint even
    # when section headings are noisy or absent.
    for pattern in STRONG_METRIC_HINTS:
        matched = 0
        for passage in ordered:
            if passage.id in seen:
                continue
            if re.search(pattern, passage.text, re.IGNORECASE) and re.search(r"\d", passage.text):
                add(passage)
                matched += 1
                if matched >= 2:
                    break
    for passage in ordered:
        if PRIORITY_SECTION_RE.search(passage.section or ""):
            add(passage)
    for passage in ordered:
        if METRIC_HINT_RE.search(passage.text):
            add(passage)
    if not selected:
        for passage in ordered:
            add(passage)
            if total >= max_chars:
                break
    return sorted(selected, key=lambda passage: passage.charStart)


def ingest_company(
    company: str,
    as_of: Optional[str] = None,
    *,
    persist: Optional[Callable[[str, Sequence[Any]], None]] = None,
    on_event: Optional[Callable[[str, str], None]] = None,
    refresh: bool = False,
    fetcher: Optional[HttpFetcher] = None,
    forms: Sequence[str] = edgar.TARGET_FORMS,
    root: Optional[Path | str] = None,
) -> IngestResult:
    """Resolve, download and parse every requested filing for one company.

    ``persist(kind, records)`` is how the orchestrator writes Filing/Passage records
    through its Mongo layer; this module never opens a database.
    ``on_event(stage, message)`` feeds the SSE progress stream.
    """
    fetcher = fetcher or HttpFetcher()
    emit = on_event or (lambda stage, message: None)

    try:
        emit("ingesting", f"Resolving {company}")
        profile = edgar.resolve_company(company, fetcher=fetcher, refresh=refresh)
        emit("ingesting", f"{profile.name} (CIK {profile.cik})")
        filings = edgar.list_filings(
            profile.cik, forms=forms, fetcher=fetcher, refresh=refresh
        )
        if not filings:
            raise edgar.NoFilings(
                f"{profile.name} has no {'/'.join(forms)} filing on EDGAR"
            )
        s1_dates = [filing.filedAt for filing in filings if filing.form == "S-1"]
        if not s1_dates:
            raise edgar.NoFilings(f"{profile.name} has no S-1 registration statement")
        warnings: list[str] = []
        if not any(filing.form == "424B4" for filing in filings):
            warnings.append("No 424B4 prospectus found; the IPO price will be unavailable.")

        passages: list[Passage] = []
        for filing in filings:
            emit("ingesting", f"{filing.form} filed {filing.filedAt}")
            passages.extend(
                ingest_filing(filing, fetcher=fetcher, refresh=refresh, root=root)
            )

        company_info = profile.to_dict()
        company_info.update(
            {
                "first_s1_date": min(s1_dates),
                "as_of": as_of,
                "filings": len(filings),
                "passages": len(passages),
            }
        )
        if persist is not None:
            persist("filings", filings)
            persist("passages", passages)
        return IngestResult(
            ok=True,
            company=company_info,
            filings=filings,
            passages=passages,
            warnings=warnings,
        )
    except EdgarError as exc:
        return IngestResult(
            ok=False,
            company={"query": str(company), "as_of": as_of},
            filings=[],
            passages=[],
            reason=str(exc),
        )


__all__ = [
    "IngestResult",
    "canonicalize_html",
    "chunk_spans",
    "cover_and_summary_passages",
    "get_passage",
    "ingest_company",
    "ingest_filing",
    "ingest_filings",
    "load_canonical",
    "load_filing",
]
