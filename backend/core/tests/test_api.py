import os

os.environ["USE_FIXTURES"] = "1"
os.environ["ARCHIL_API_KEY"] = ""
os.environ["COGNEE_API_KEY"] = ""
os.environ["COGNEE_SERVICE_URL"] = ""
os.environ["MONGODB_URI"] = ""

from fastapi.testclient import TestClient

from backend.core.app import app
from backend.core.db import Store, set_store
from backend.core.memory import recall_rejection, remember_rejection

client = TestClient(app)


def setup_function():
    os.environ["ARCHIL_API_KEY"] = ""
    os.environ["COGNEE_API_KEY"] = ""
    os.environ["COGNEE_SERVICE_URL"] = ""
    os.environ["MONGODB_URI"] = ""
    set_store(Store())


def _start() -> str:
    response = client.post("/runs", json={"company": "Northwind Ledger, Inc.", "asOf": "2026-11-20", "mode": "backtest"})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_export_stays_blocked_until_the_queue_is_empty():
    run_id = _start()
    queue = client.get(f"/runs/{run_id}/queue")
    assert queue.status_code == 200
    open_items = [row for row in queue.json() if row["status"] == "open"]
    assert len(open_items) == 5

    blocked = client.post(f"/runs/{run_id}/export")
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["openCount"] == 5

    for item in open_items:
        resolved = client.post(f"/queue/{item['id']}/resolve", json={"resolvedBy": "hide"})
        assert resolved.status_code == 200
        assert resolved.json()["resolvedAt"]

    ready = client.get(f"/runs/{run_id}/events")
    assert "export_ready" in ready.text

    exported = client.post(f"/runs/{run_id}/export")
    assert exported.status_code == 200
    assert exported.json()["stage"] == "exported"

    audit = get_audit(run_id)
    assert audit
    assert all(row["when"] and row["who"] for row in audit)


def test_cognee_without_a_service_url_stays_on_local_notes():
    import asyncio
    import time

    os.environ["COGNEE_API_KEY"] = "key-test"
    os.environ["COGNEE_SERVICE_URL"] = ""
    store = set_and_get()
    started = time.perf_counter()
    asyncio.run(remember_rejection(store, "Quillmark Payments, Inc.", "payments processor"))
    reason = asyncio.run(recall_rejection(store, "Quillmark Payments, Inc."))
    assert reason == "payments processor"
    assert time.perf_counter() - started < 2


def test_rejected_peer_is_preflagged_on_the_next_run():
    import asyncio

    asyncio.run(remember_rejection(set_and_get(), "Quillmark Payments, Inc.", "payments processor, not a software peer"))
    run_id = _start()
    queue = client.get(f"/runs/{run_id}/queue").json()
    peer_items = [row for row in queue if row["kind"] == "peer" and row["status"] == "open"]
    assert len(peer_items) == 1
    assert "payments processor, not a software peer" in peer_items[0]["reason"]


def test_passage_returns_the_quoted_source():
    run_id = _start()
    valuation = client.get(f"/runs/{run_id}/valuation")
    assert valuation.status_code == 200
    assert valuation.json()["method"] == "ev_revenue"
    peers = client.get(f"/runs/{run_id}/peers").json()
    assert len(peers) == 5
    passage_id = None
    for peer in peers:
        if peer["decision"] == "proposed":
            decided = client.post(f"/peers/{peer['id']}/decision", json={"decision": "approved", "resolvedBy": "hide"})
            assert decided.status_code == 200
    diffs = client.get(f"/runs/{run_id}/diff").json()
    assert diffs
    passage_id = diffs[0]["versions"][0]["source"]["passageId"]
    passage = client.get(f"/passages/{passage_id}")
    assert passage.status_code == 200
    quote = diffs[0]["versions"][0]["source"]["quote"]
    assert quote in passage.json()["text"]


def test_missing_cik_is_filled_from_the_s1():
    run_id = _start()
    bundle = client.get(f"/runs/{run_id}")
    assert bundle.status_code == 200, bundle.text
    body = bundle.json()
    assert body["run"]["cik"] == "0001999001"
    s1 = [row for row in body["filings"] if row["form"] == "S-1" and row["cik"] == body["run"]["cik"]]
    assert s1


def test_provided_cik_is_kept():
    response = client.post(
        "/runs",
        json={"company": "Northwind Ledger, Inc.", "asOf": "2026-11-20", "mode": "backtest", "cik": "0001234567"},
    )
    assert response.status_code == 200, response.text
    bundle = client.get(f"/runs/{response.json()['id']}")
    assert bundle.status_code == 200, bundle.text
    assert bundle.json()["run"]["cik"] == "0001234567"


def test_get_run_returns_the_bundle():
    from shared.schemas import RunBundle

    run_id = _start()
    missing = client.get("/runs/run_missing")
    assert missing.status_code == 404

    response = client.get(f"/runs/{run_id}")
    assert response.status_code == 200, response.text
    bundle = RunBundle.model_validate(response.json())
    assert bundle.run.id == run_id
    assert bundle.filings and bundle.passages and bundle.metrics and bundle.peers
    assert bundle.valuation.method
    assert bundle.diffItems and bundle.reviewItems


def test_live_failure_shows_the_demo_company():
    os.environ["USE_FIXTURES"] = "0"

    async def boom(run, bundle):
        raise RuntimeError("edgar down")

    import backend.core.orchestrator as orchestrator

    original = orchestrator._from_modules
    orchestrator._from_modules = boom
    try:
        response = client.post("/runs", json={"company": "Figma", "asOf": "2026-11-20", "mode": "backtest"})
        assert response.status_code == 200, response.text
        run_id = response.json()["id"]
        bundle = client.get(f"/runs/{run_id}")
        assert bundle.status_code == 200, bundle.text
        assert bundle.json()["run"]["company"] == "Northwind Ledger, Inc."
        events = client.get(f"/runs/{run_id}/events")
        assert "Live data failed; showing the demo company." in events.text
        assert "Figma" not in bundle.json()["run"]["company"]
    finally:
        orchestrator._from_modules = original
        os.environ["USE_FIXTURES"] = "1"


def set_and_get():
    from backend.core.db import get_store

    return get_store()


def get_audit(run_id: str):
    return set_and_get().list_audit(run_id)
