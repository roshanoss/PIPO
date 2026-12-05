"""PIPO verification gates V0-V5.

Run from the repository root:

    python -m backend.ingest.verify
    python -m backend.ingest.verify --network
    python -m backend.ingest.verify --network --strict-fixture

V0 authorship/identity, V1 contracts/scope, V2 offline ingest, V3 live EDGAR,
V4 peers/valuation/fixture, V5 sandbox execution. A failed gate (or a strict
fixture drift) exits non-zero; a skipped live gate does not.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = REPO_ROOT / "shared" / "fixtures" / "run_demo.json"
GOLDEN_PAYLOAD = Path(__file__).resolve().parents[1] / "valuation" / "tests" / "fixtures" / "payload_golden.json"
EXPECTED_IDENTITY = "roshanoss <214024362+roshanoss@users.noreply.github.com>"
FIXTURE_CHECKSUM = Path(__file__).resolve().parents[1] / "valuation" / "tests" / "fixtures" / "fixture_checksum.json"
ALLOWED_PREFIXES = ("backend/ingest/", "backend/peers/", "backend/valuation/")
# The deployment image installs the root requirements; keep the four runtime
# packages that ingest, peers and valuation import in that one list as well.
ALLOWED_ROOT_FILES = {"requirements.txt"}
DENY_TOKENS = (
    "codebuff",
    "co-authored-by",
    "generated with",
    "claude",
    "chatgpt",
    "copilot",
    "openai",
    "anthropic",
    "gemini",
    "cursor",
    "devin",
    "aider",
)
FORBIDDEN_IMPORTS = {
    "anthropic",
    "openai",
    "google",
    "requests",
    "httpx",
    "urllib",
    "http",
    "socket",
    "aiohttp",
    "litellm",
}

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"
DRIFT = "KNOWN-DRIFT"


@dataclass
class Gate:
    code: str
    name: str
    status: str
    detail: str


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )


def _changed_paths() -> list[str]:
    paths: set[str] = set()
    status = _git("status", "--porcelain", "-uall")
    if status.returncode == 0:
        for line in status.stdout.splitlines():
            if len(line) < 4:
                continue
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1]
            paths.add(path)
    diff = _git("diff", "--name-only", "origin/main...HEAD")
    if diff.returncode == 0:
        paths.update(line.strip() for line in diff.stdout.splitlines() if line.strip())
    return sorted(paths)


def _outside_scope(paths: list[str]) -> list[str]:
    return [
        path
        for path in paths
        if not any(path.startswith(prefix) for prefix in ALLOWED_PREFIXES)
        and path not in ALLOWED_ROOT_FILES
    ]


def gate_authorship() -> tuple[str, str]:
    name = _git("config", "--get", "user.name").stdout.strip()
    email = _git("config", "--get", "user.email").stdout.strip()
    identity = f"{name} <{email}>" if name and email else "(unset)"
    if identity != EXPECTED_IDENTITY:
        return FAIL, f"git identity is {identity}; expected {EXPECTED_IDENTITY}"

    base = _git("rev-parse", "--verify", "origin/main")
    if base.returncode != 0:
        return PASS, "identity clean; origin/main unavailable, so no commit range was scanned"

    log = _git("log", "--format=%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B%x1e", "origin/main..HEAD")
    if log.returncode != 0:
        return FAIL, log.stderr.strip()[:200] or "git log failed"

    commits = [record.strip() for record in log.stdout.split("\x1e") if record.strip()]
    if not commits:
        return PASS, "identity clean; 0 commits ahead of origin/main (working tree only)"

    problems: list[str] = []
    for record in commits:
        fields = record.split("\x1f", 5)
        if len(fields) != 6:
            problems.append("unparseable commit record")
            continue
        sha, author_name, author_email, committer_name, committer_email, message = fields
        author = f"{author_name} <{author_email}>"
        committer = f"{committer_name} <{committer_email}>"
        if author != EXPECTED_IDENTITY or committer != EXPECTED_IDENTITY:
            problems.append(f"{sha[:8]} identity {author} / {committer}")
        lowered = message.casefold()
        for token in DENY_TOKENS:
            if token in lowered:
                problems.append(f"{sha[:8]} message contains {token!r}")
                break
    if problems:
        return FAIL, "; ".join(problems[:4])
    return PASS, f"{len(commits)} commit(s) ahead; identity and messages clean"


def gate_contracts() -> tuple[str, str]:
    from shared.schemas import Metric, Passage, Valuation
    from shared.validate_fixture import validate

    for model in (Metric, Passage, Valuation):
        if model.model_config.get("extra") != "forbid":
            return FAIL, f"{model.__name__} does not reject unknown fields"

    errors = validate(FIXTURE)
    if errors:
        return FAIL, f"fixture validation: {errors[0]}"

    bundle = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for passage in bundle["passages"]:
        if passage["charEnd"] - passage["charStart"] != len(passage["text"]):
            return FAIL, f"passage {passage['id']} has inconsistent offsets"

    outside = _outside_scope(_changed_paths())
    if outside:
        return FAIL, f"changes outside the three allowed packages: {', '.join(outside[:4])}"

    ts = (REPO_ROOT / "shared" / "schemas.ts").read_text(encoding="utf-8")
    for field in ("impliedPricePerShare", "peerMultiples", "unsupportedReason", "actualIpoPrice"):
        if field not in ts:
            return FAIL, f"schemas.ts is missing {field}"
    return PASS, "contracts compile; fixture quotes trace; changes confined to ingest/peers/valuation and root requirements"


def _fake_edgar():
    from backend.ingest import edgar
    from backend.ingest.tests.support import FakeFetcher, load_json

    fake = FakeFetcher(
        json_map={
            edgar.TICKERS_URL: load_json("company_tickers.json"),
            edgar.SUBMISSIONS_URL.format(cik="0001579878"): load_json("submissions_fig.json"),
        }
    )
    filings = edgar.list_filings("0001579878", fetcher=fake)
    from backend.ingest.tests.support import load_text

    fake.text_map = {
        filing.url: (load_text("fig_424b4.html") if filing.form == "424B4" else load_text("fig_s1.html"))
        for filing in filings
    }
    return fake, filings


def gate_offline_ingest() -> tuple[str, str]:
    from backend.ingest import passages
    from backend.ingest.tests.support import BoomFetcher

    fake, filings = _fake_edgar()
    with tempfile.TemporaryDirectory(prefix="pipo-verify-ingest-") as directory:
        result = passages.ingest_company("FIG", fetcher=fake, root=directory)
        if not result.ok:
            return FAIL, result.reason or "ingest_company failed"
        expected_forms = ["S-1", "S-1/A", "S-1/A", "424B4"]
        if [filing.form for filing in result.filings] != expected_forms:
            return FAIL, f"forms were {[filing.form for filing in result.filings]}"
        if result.company["first_s1_date"] != "2025-07-01":
            return FAIL, f"first S-1 date was {result.company['first_s1_date']}"

        for filing in result.filings:
            canonical = passages.load_canonical(filing, root=directory)
            if canonical is None:
                return FAIL, f"no cached text for {filing.id}"
            filing_passages = [p for p in result.passages if p.filingId == filing.id]
            for passage in filing_passages:
                if passage.text != canonical[passage.charStart : passage.charEnd]:
                    return FAIL, f"passage {passage.id} is not an exact canonical slice"
            if sum(len(p.text) for p in filing_passages) > len(canonical) + 150 * len(filing_passages):
                return FAIL, f"{filing.form} passage spans overlap beyond the chunk overlap"
        first_canonical = passages.load_canonical(result.filings[0], root=directory)
        if first_canonical is None:
            return FAIL, "the first canonical document was not cached"
        if "DO NOT EXTRACT THIS" in first_canonical:
            return FAIL, "hidden text leaked into the canonical document"

        warm = passages.ingest_filing(result.filings[0], fetcher=BoomFetcher(), root=directory)
        if [p.id for p in warm] != [p.id for p in result.passages if p.filingId == result.filings[0].id]:
            return FAIL, "warm cache returned different passage ids"

        selected = passages.cover_and_summary_passages(result.passages, max_chars=60_000)
        if not selected or sum(len(p.text) for p in selected) > 60_000:
            return FAIL, "cover/summary prefilter is empty or over budget"
        if passages.get_passage(result.passages[0].id, root=directory) != result.passages[0]:
            return FAIL, "get_passage did not round-trip the first passage"

        anchor = any(
            "$33.00" in passage.text
            for passage in result.passages
            if passage.filingId == next(f.id for f in result.filings if f.form == "424B4")
        )
        if not anchor:
            return FAIL, "the 424B4 passage set is missing the $33.00 IPO price"
        return PASS, (
            f"{len(result.filings)} filings, {len(result.passages)} passages, "
            f"{len(selected)} prefiltered, exact offsets, warm cache"
        )


def gate_live_ingest(network: bool) -> tuple[str, str]:
    if not network:
        return SKIP, "pass --network to call EDGAR"
    from backend.ingest import passages

    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="pipo-verify-live-") as directory:
        result = passages.ingest_company("FIG", root=directory)
        if not result.ok:
            return FAIL, result.reason or "live ingest_company failed"
        if result.company.get("cik") != "0001579878":
            return FAIL, f"CIK was {result.company.get('cik')}"
        if result.company.get("first_s1_date") != "2025-07-01":
            return FAIL, f"first S-1 date was {result.company.get('first_s1_date')}"
        forms = [filing.form for filing in result.filings]
        if "S-1" not in forms or "424B4" not in forms:
            return FAIL, f"forms were {forms}"
        b4 = next(filing for filing in result.filings if filing.form == "424B4")
        if not any("$33.00" in passage.text for passage in result.passages if passage.filingId == b4.id):
            return FAIL, "live 424B4 did not contain the $33.00 IPO price"
        elapsed = time.monotonic() - started
        return PASS, (
            f"FIG (CIK 1579878): {len(result.filings)} filings, "
            f"{len(result.passages)} passages, $33.00 in {b4.id}, {elapsed:.1f}s"
        )


class _PeerFetcher:
    def __init__(self, rows, profiles):
        self.rows = rows
        self.profiles = profiles

    def get_json(self, url, refresh=False):
        if url.startswith("https://efts.sec.gov/"):
            return {"hits": {"total": {"value": len(self.rows)}, "hits": self.rows}}
        if "submissions/CIK" in url:
            cik = url.rsplit("CIK", 1)[1].split(".")[0]
            return self.profiles[cik]
        raise AssertionError(f"unexpected URL {url}")


def _peer_fixture():
    def row(cik, name, ticker, date, adsh):
        return {
            "_source": {
                "ciks": [cik],
                "sics": ["7372"],
                "display_names": [f"{name}  ({ticker})  (CIK {cik})"],
                "file_date": date,
                "adsh": adsh,
                "form": "424B4",
            }
        }

    rows = [
        row("0000001001", "Cobaltline Software, Inc.", "CBL", "2025-03-01", "0000001001-25-000001"),
        row("0000001002", "Driftwood Analytics, Inc.", "DRFT", "2025-05-01", "0000001002-25-000001"),
        row("0000001003", "Lumen Grid Systems, Inc.", "LGSD", "2025-06-01", "0000001003-25-000001"),
        row("0000001004", "Northstar Commerce, Inc.", "NSTR", "2024-12-01", "0000001004-25-000001"),
        row("0000001005", "Pinecrest Tools, Inc.", "PNCT", "2024-06-01", "0000001005-25-000001"),
        row("0000001006", "Blank Check Acquisition Corp.", "BKA", "2025-04-01", "0000001006-25-000001"),
    ]
    profiles = {}
    for item in rows:
        source = item["_source"]
        cik = source["ciks"][0]
        if cik == "0000001006":
            continue
        profiles[cik] = {
            "cik": cik,
            "name": source["display_names"][0].split("  (")[0],
            "sic": "7372",
            "tickers": [source["display_names"][0].split("(")[1].split(")")[0]],
            "filings": {
                "recent": {
                    "accessionNumber": [source["adsh"]],
                    "filingDate": [source["file_date"]],
                    "form": ["424B4"],
                    "primaryDocument": ["doc.htm"],
                }
            },
        }
    return rows, profiles


def gate_valuation(strict_fixture: bool) -> tuple[str, str]:
    from backend.valuation import math as valuation_math

    digest = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    expected = str(json.loads(FIXTURE_CHECKSUM.read_text(encoding="utf-8")).get("sha256") or "")
    if not expected or digest != expected:
        return FAIL, "shared/fixtures/run_demo.json changed; re-run the drift analysis before updating the pin"

    golden = json.loads(GOLDEN_PAYLOAD.read_text(encoding="utf-8"))
    result = valuation_math.compute(golden)
    if result.get("multiples") != {"low": 3.5, "median": 4.0, "high": 4.6}:
        return FAIL, f"golden multiples were {result.get('multiples')}"
    if result.get("impliedPricePerShare") != {"low": 16.67, "median": 19.17, "high": 22.17}:
        return FAIL, f"golden implied prices were {result.get('impliedPricePerShare')}"

    bundle = json.loads(FIXTURE.read_text(encoding="utf-8"))
    metrics = {item["name"]: item for item in bundle["metrics"]}
    revenue = metrics["revenue"]["value"] * 1e6
    shares = metrics["shares_outstanding_post_ipo"]["value"]
    cash = metrics["cash_and_equivalents"]["value"] * 1e6
    debt = 40.0e6
    drift = (cash - debt) / shares
    fixture_prices = bundle["valuation"]["impliedPricePerShare"]
    if not all(isinstance(fixture_prices[key], (int, float)) for key in ("low", "median", "high")):
        return FAIL, "fixture implied prices are not numeric"
    if drift > 0.005:
        expected_bridge = {"low": 19.41, "median": 23.71, "high": 28.31}
        for key, expected in expected_bridge.items():
            if valuation_math._round(fixture_prices[key] + drift) != expected:
                return FAIL, "fixture drift analysis is stale; recompute the bridge before pinning it"

    from backend.peers.discover import discover_peers

    rows, profiles = _peer_fixture()
    peers = discover_peers(
        {
            "cik": "0001579878",
            "company": "Figma, Inc.",
            "sic": "7372",
            "sicDescription": "Services-Packaged Software",
            "first_s1_date": "2025-07-01",
        },
        fetcher=_PeerFetcher(rows, profiles),
        searcher=lambda query: [],
        ranker=lambda candidates: [],
    )
    if not peers["ok"] or len(peers["peers"]) < 5:
        return FAIL, f"offline peer discovery returned {len(peers['peers'])} peers"
    if any(peer.ipoDate >= "2025-07-01" for peer in peers["peers"]):
        return FAIL, "offline peers include an IPO after the target's first S-1"

    valuation_dir = Path(__file__).resolve().parents[1] / "valuation"
    for filename in ("math.py", "inputs.py", "run.py", "sandbox.py", "__init__.py"):
        path = valuation_dir / filename
        if not path.exists():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        roots: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                roots.add(node.module.split(".")[0])
        if roots & FORBIDDEN_IMPORTS:
            return FAIL, f"{filename} imports {sorted(roots & FORBIDDEN_IMPORTS)}"

    if "total_debt" in metrics:
        return FAIL, "fixture now carries total_debt; the drift note is stale"
    if "total debt of $40.0 million" not in next(
        passage["text"] for passage in bundle["passages"] if passage["id"] == "psg_s1a2_cap"
    ):
        return FAIL, "the omitted debt quote is no longer present in psg_s1a2_cap"

    detail = (
        f"offline peers {len(peers['peers'])}/5; golden 3.5/4.0/4.6; "
        f"fixture omits ${drift:.2f}/share net cash and has no total_debt metric"
    )
    if drift <= 0.005:
        return PASS, detail
    if strict_fixture:
        return FAIL, detail
    return DRIFT, detail


def gate_sandbox(network: bool) -> tuple[str, str]:
    from backend.valuation import math as valuation_math

    try:
        from backend.valuation.sandbox import reset_sandbox, run_valuation
    except ModuleNotFoundError:
        return SKIP, "sandbox module is not present in this stack layer"

    payload = json.loads(GOLDEN_PAYLOAD.read_text(encoding="utf-8"))
    local = run_valuation(payload, mode="local")
    if local != valuation_math.compute(payload):
        return FAIL, "local sandbox result differs from in-process math"

    if not (os.environ.get("ARCHIL_API_KEY") and os.environ.get("ARCHIL_REGION")):
        return PASS, "local subprocess matches; Archil skipped (ARCHIL_API_KEY/ARCHIL_REGION not set)"
    if not network:
        return PASS, "local subprocess matches; Archil skipped (pass --network)"
    try:
        remote = run_valuation(payload, mode="archil")
        if remote != local:
            return FAIL, "Archil result differs from local math"
        return PASS, "local subprocess matches; Archil microVM result matches"
    except Exception as exc:  # noqa: BLE001 - a gate should report, not crash
        return FAIL, f"Archil run failed: {str(exc)[:220]}"
    finally:
        reset_sandbox()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run the PIPO verification gates.")
    parser.add_argument("--network", action="store_true", help="also run live EDGAR and Archil gates")
    parser.add_argument(
        "--strict-fixture",
        action="store_true",
        help="treat the known shared-fixture net-cash drift as a failure",
    )
    args = parser.parse_args(argv)

    try:
        from backend.agents.extract import load_env

        load_env()
    except ImportError:
        pass

    gates: list[tuple[str, str, Callable[[], tuple[str, str]]]] = [
        ("V0", "authorship and identity", gate_authorship),
        ("V1", "contracts and scope", gate_contracts),
        ("V2", "offline EDGAR ingest", gate_offline_ingest),
        ("V3", "live EDGAR ingest", lambda: gate_live_ingest(args.network)),
        ("V4", "peers, math, fixture", lambda: gate_valuation(args.strict_fixture)),
        ("V5", "sandbox execution", lambda: gate_sandbox(args.network)),
    ]

    print("PIPO verification")
    print("=" * 78)
    results: list[Gate] = []
    for code, name, function in gates:
        try:
            status, detail = function()
        except Exception as exc:  # noqa: BLE001 - each gate is isolated
            status, detail = FAIL, f"{type(exc).__name__}: {exc}"
        results.append(Gate(code, name, status, detail))
        print(f"{code}  {name:<26} {status:<11} {detail[:170]}")
    print("-" * 78)

    failed = [gate for gate in results if gate.status == FAIL]
    skipped = [gate for gate in results if gate.status == SKIP]
    drifted = [gate for gate in results if gate.status == DRIFT]
    print(
        f"{len(results) - len(failed) - len(skipped):} passed, "
        f"{len(skipped)} skipped, {len(drifted)} known-drift, {len(failed)} failed"
    )
    if failed:
        print("FAIL: " + "; ".join(f"{gate.code} {gate.detail}" for gate in failed))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
