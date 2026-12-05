"""PIPO API: runs, the review queue, and the export gate."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict

from shared.schemas import Peer, ReviewItem, Run, RunBundle, RunMode

from backend.core.archil_client import connect as archil_connect
from backend.core.db import get_store
from backend.core.envfile import load_local_env
from backend.core.memory import remember_rejection
from backend.core.orchestrator import orchestrate

load_local_env()


class CreateRun(BaseModel):
    model_config = ConfigDict(extra="ignore")
    company: str
    asOf: str
    mode: RunMode = "backtest"
    cik: str = ""


class PeerDecisionBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    decision: Literal["approved", "rejected"]
    reason: str = ""
    resolvedBy: str = "analyst"


class ResolveBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    resolvedBy: str = "analyst"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _public_run(doc: dict) -> Run:
    return Run.model_validate({k: v for k, v in doc.items() if k != "runId"})


def _audit(run_id: str, who: str, what: str, ref_id: str = "") -> None:
    get_store().append_audit(
        {
            "id": f"aud_{uuid.uuid4().hex[:12]}",
            "runId": run_id,
            "who": who,
            "what": what,
            "refId": ref_id,
            "when": _now(),
        }
    )


def _resolve_open_for(run_id: str, ref_id: str, who: str, what: str) -> None:
    store = get_store()
    for row in store.list_reviews(run_id):
        if row.get("refId") == ref_id and row.get("status") == "open":
            updated = {**row, "status": "resolved", "resolvedBy": who, "resolvedAt": _now()}
            store.save_review(updated)
            _audit(run_id, who, what, row["id"])
    _refresh_stage(run_id)


def _refresh_stage(run_id: str) -> None:
    store = get_store()
    run = store.get_run(run_id)
    if run is None or run.get("stage") in {"created", "ingesting", "exported"}:
        return
    if store.open_reviews(run_id):
        return
    if run.get("stage") != "export_ready":
        store.save_run({**run, "stage": "export_ready"})
        store.append_event(
            {
                "id": f"evt_{uuid.uuid4().hex[:12]}",
                "runId": run_id,
                "stage": "export_ready",
                "message": "The queue is empty. Export is open.",
                "at": _now(),
            }
        )


def create_app() -> FastAPI:
    app = FastAPI(title="PIPO")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/")
    def root() -> dict:
        return {
            "ok": True,
            "health": "/health",
            "archil": "/archil",
            "createRun": "POST /runs",
            "export": "POST /runs/{id}/export",
        }

    @app.get("/archil")
    def archil() -> dict:
        return archil_connect()

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.post("/runs", response_model=Run)
    def create_run(body: CreateRun, tasks: BackgroundTasks) -> Run:
        run = Run(
            id=f"run_{uuid.uuid4().hex[:8]}",
            company=body.company,
            cik=body.cik,
            asOf=body.asOf,
            mode=body.mode,
            stage="created",
        )
        get_store().save_run(run.model_dump())
        tasks.add_task(orchestrate, run.id)
        return run

    @app.get("/runs/{run_id}", response_model=RunBundle, response_model_exclude_none=True)
    def get_run(run_id: str) -> RunBundle:
        store = get_store()
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        bundle = store.run_bundle(run_id)
        if bundle is None:
            raise HTTPException(status_code=404, detail="run not ready")
        return RunBundle.model_validate(bundle)

    @app.get("/runs/{run_id}/events")
    def events(run_id: str) -> StreamingResponse:
        store = get_store()
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")

        def stream():
            seen = 0
            idle = 0
            while idle < 50:
                rows = store.list_events(run_id)
                while seen < len(rows):
                    yield f"data: {json.dumps(rows[seen])}\n\n"
                    seen += 1
                    idle = 0
                run = store.get_run(run_id) or {}
                if seen and run.get("stage") in {"review", "export_ready", "exported"}:
                    yield "event: done\ndata: {}\n\n"
                    return
                idle += 1
                import time

                time.sleep(0.05)
            yield "event: done\ndata: {}\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.get("/runs/{run_id}/peers", response_model=list[Peer])
    def list_peers(run_id: str) -> list[Peer]:
        _require_run(run_id)
        return [Peer.model_validate({k: v for k, v in row.items() if k != "runId"}) for row in get_store().list_peers(run_id)]

    @app.post("/peers/{peer_id}/decision", response_model=Peer)
    async def decide_peer(peer_id: str, body: PeerDecisionBody) -> Peer:
        store = get_store()
        row = store.get_peer(peer_id)
        if row is None:
            raise HTTPException(status_code=404, detail="peer not found")
        updated = {**row, "decision": body.decision}
        store.save_peer(updated)
        run_id = str(row.get("runId", ""))
        if body.decision == "rejected":
            reason = body.reason or "Rejected by the analyst."
            await remember_rejection(store, str(row.get("company", "")), reason, peer_id)
            _resolve_open_for(run_id, peer_id, body.resolvedBy, f"rejected peer {row.get('company')}: {reason}")
        else:
            _resolve_open_for(run_id, peer_id, body.resolvedBy, f"approved peer {row.get('company')}")
        return Peer.model_validate({k: v for k, v in updated.items() if k != "runId"})

    @app.get("/runs/{run_id}/valuation")
    def valuation(run_id: str) -> dict:
        _require_run(run_id)
        doc = get_store().get_valuation(run_id)
        if doc is None:
            raise HTTPException(status_code=404, detail="valuation not ready")
        doc.pop("runId", None)
        doc.pop("id", None)
        return doc

    @app.get("/runs/{run_id}/diff")
    def diff(run_id: str) -> list[dict]:
        _require_run(run_id)
        rows = []
        for row in get_store().list_diffs(run_id):
            row.pop("runId", None)
            rows.append(row)
        return rows

    @app.get("/runs/{run_id}/queue", response_model=list[ReviewItem])
    def queue(run_id: str) -> list[ReviewItem]:
        _require_run(run_id)
        return [ReviewItem.model_validate(row) for row in get_store().list_reviews(run_id)]

    @app.post("/queue/{item_id}/resolve", response_model=ReviewItem)
    def resolve_item(item_id: str, body: ResolveBody) -> ReviewItem:
        store = get_store()
        row = store.get_review(item_id)
        if row is None:
            raise HTTPException(status_code=404, detail="review item not found")
        if row.get("status") != "resolved":
            row = {**row, "status": "resolved", "resolvedBy": body.resolvedBy, "resolvedAt": _now()}
            store.save_review(row)
            _audit(str(row["runId"]), body.resolvedBy, f"resolved {row['kind']} {row['refId']}", item_id)
            _refresh_stage(str(row["runId"]))
        return ReviewItem.model_validate(row)

    @app.post("/runs/{run_id}/export")
    def export_run(run_id: str) -> dict:
        store = get_store()
        run = _require_run(run_id)
        open_items = store.open_reviews(run_id)
        if open_items:
            count = len(open_items)
            noun = "item" if count == 1 else "items"
            raise HTTPException(
                status_code=409,
                detail={"openCount": count, "message": f"Export blocked: {count} review {noun} still open."},
            )
        store.save_run({**run, "stage": "exported"})
        _audit(run_id, "analyst", "exported run", run_id)
        return {"ok": True, "stage": "exported"}

    @app.get("/passages/{passage_id}")
    def passage(passage_id: str) -> dict:
        row = get_store().get_passage(passage_id)
        if row is None:
            raise HTTPException(status_code=404, detail="passage not found")
        row.pop("runId", None)
        return row

    return app


def _require_run(run_id: str) -> dict:
    run = get_store().get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run


app = create_app()
