"""Mongo helpers for PIPO. Callers pass and receive schema dicts, not queries.

Set MONGODB_URI to use Atlas. With no URI, an in-memory store is used so the
API and tests run before a database is reachable.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

log = logging.getLogger(__name__)

_COLLECTIONS = (
    "runs",
    "filings",
    "passages",
    "metrics",
    "peers",
    "valuations",
    "diffs",
    "review_items",
    "audit_log",
    "events",
    "analyst_memory",
)


def _clean(row: Optional[dict]) -> Optional[dict]:
    if row is None:
        return None
    row.pop("_id", None)
    return row


class Store:
    def __init__(self, db: Any = None) -> None:
        self.db = db
        self.mem: dict[str, Any] = {name: {} for name in _COLLECTIONS}
        self.mem["audit_log"] = []
        self.mem["events"] = []
        self.mem["analyst_memory"] = []

    @classmethod
    def from_env(cls) -> "Store":
        from backend.core.envfile import env_value

        uri = env_value("MONGODB_URI")
        if not uri.startswith(("mongodb://", "mongodb+srv://")):
            if uri:
                log.warning("MONGODB_URI is not a mongodb:// or mongodb+srv:// URL; using in-memory store")
            return cls()
        from pymongo import MongoClient

        client = MongoClient(uri, serverSelectionTimeoutMS=4000)
        return cls(client["pipo"])

    def _put(self, col: str, doc: dict) -> None:
        if self.db is None:
            self.mem[col][doc["id"]] = doc
            return
        self.db[col].replace_one({"_id": doc["id"]}, {**doc, "_id": doc["id"]}, upsert=True)

    def _get(self, col: str, doc_id: str) -> Optional[dict]:
        if self.db is None:
            row = self.mem[col].get(doc_id)
            return dict(row) if row else None
        return _clean(self.db[col].find_one({"_id": doc_id}))

    def _list(self, col: str, run_id: str) -> list[dict]:
        if self.db is None:
            return [dict(row) for row in self.mem[col].values() if row.get("runId") == run_id]
        return [_clean(row) for row in self.db[col].find({"runId": run_id})]

    def replace_run_docs(self, col: str, run_id: str, docs: list[dict]) -> None:
        if self.db is None:
            self.mem[col] = {k: v for k, v in self.mem[col].items() if v.get("runId") != run_id}
            for doc in docs:
                self.mem[col][doc["id"]] = doc
            return
        self.db[col].delete_many({"runId": run_id})
        if docs:
            self.db[col].insert_many([{**doc, "_id": doc["id"]} for doc in docs])

    def save_run(self, doc: dict) -> None:
        self._put("runs", doc)

    def get_run(self, run_id: str) -> Optional[dict]:
        return self._get("runs", run_id)

    def save_filings(self, run_id: str, docs: list[dict]) -> None:
        self.replace_run_docs("filings", run_id, docs)

    def save_passages(self, run_id: str, docs: list[dict]) -> None:
        self.replace_run_docs("passages", run_id, docs)

    def get_passage(self, passage_id: str) -> Optional[dict]:
        return self._get("passages", passage_id)

    def save_metrics(self, run_id: str, docs: list[dict]) -> None:
        self.replace_run_docs("metrics", run_id, docs)

    def list_metrics(self, run_id: str) -> list[dict]:
        return self._list("metrics", run_id)

    def save_peers(self, run_id: str, docs: list[dict]) -> None:
        self.replace_run_docs("peers", run_id, docs)

    def list_peers(self, run_id: str) -> list[dict]:
        return self._list("peers", run_id)

    def get_peer(self, peer_id: str) -> Optional[dict]:
        return self._get("peers", peer_id)

    def save_peer(self, doc: dict) -> None:
        self._put("peers", doc)

    def save_valuation(self, run_id: str, doc: dict) -> None:
        self._put("valuations", {**doc, "id": run_id, "runId": run_id})

    def get_valuation(self, run_id: str) -> Optional[dict]:
        return self._get("valuations", run_id)

    def save_diffs(self, run_id: str, docs: list[dict]) -> None:
        self.replace_run_docs("diffs", run_id, docs)

    def list_diffs(self, run_id: str) -> list[dict]:
        return self._list("diffs", run_id)

    def save_reviews(self, run_id: str, docs: list[dict]) -> None:
        self.replace_run_docs("review_items", run_id, docs)

    def list_reviews(self, run_id: str) -> list[dict]:
        return self._list("review_items", run_id)

    def get_review(self, item_id: str) -> Optional[dict]:
        return self._get("review_items", item_id)

    def save_review(self, doc: dict) -> None:
        self._put("review_items", doc)

    def open_reviews(self, run_id: str) -> list[dict]:
        return [row for row in self.list_reviews(run_id) if row.get("status") == "open"]

    def run_bundle(self, run_id: str) -> Optional[dict]:
        """Full RunBundle for GET /runs/{id}. None until valuation has been saved."""
        run = self.get_run(run_id)
        valuation = self.get_valuation(run_id)
        if run is None or valuation is None:
            return None

        def drop(row: dict, *keys: str) -> dict:
            hidden = {"runId", "_id", *keys}
            return {key: value for key, value in row.items() if key not in hidden}

        return {
            "run": drop(run),
            "filings": [drop(row) for row in self._list("filings", run_id)],
            "passages": [drop(row) for row in self._list("passages", run_id)],
            "metrics": [drop(row) for row in self.list_metrics(run_id)],
            "peers": [drop(row) for row in self.list_peers(run_id)],
            "valuation": drop(valuation, "id"),
            "diffItems": [drop(row) for row in self.list_diffs(run_id)],
            "reviewItems": [dict(row) for row in self.list_reviews(run_id)],
        }

    def append_audit(self, doc: dict) -> None:
        if self.db is None:
            self.mem["audit_log"].append(doc)
            return
        self.db["audit_log"].insert_one({**doc, "_id": doc["id"]})

    def list_audit(self, run_id: str) -> list[dict]:
        if self.db is None:
            return [dict(row) for row in self.mem["audit_log"] if row.get("runId") == run_id]
        return [_clean(row) for row in self.db["audit_log"].find({"runId": run_id})]

    def append_event(self, doc: dict) -> None:
        if self.db is None:
            self.mem["events"].append(doc)
            return
        self.db["events"].insert_one({**doc, "_id": doc["id"]})

    def list_events(self, run_id: str) -> list[dict]:
        if self.db is None:
            rows = [row for row in self.mem["events"] if row.get("runId") == run_id]
        else:
            rows = [_clean(row) for row in self.db["events"].find({"runId": run_id})]
        return sorted(rows, key=lambda row: row.get("at", ""))

    def remember(self, doc: dict) -> None:
        if self.db is None:
            self.mem["analyst_memory"].append(doc)
            return
        self.db["analyst_memory"].insert_one({**doc, "_id": doc["id"]})

    def memories(self) -> list[dict]:
        if self.db is None:
            return [dict(row) for row in self.mem["analyst_memory"]]
        return [_clean(row) for row in self.db["analyst_memory"].find()]


_store: Optional[Store] = None


def get_store() -> Store:
    global _store
    if _store is None:
        _store = Store.from_env()
    return _store


def set_store(store: Store) -> None:
    global _store
    _store = store
