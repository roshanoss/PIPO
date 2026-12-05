import asyncio

from backend.core import memory
from backend.core.db import Store

NO_ANSWER = [{"kind": "graph_completion", "text": "I could not find an answer to this in your memory."}]
AETHER = [{"kind": "graph_completion", "text": "Aether Holdings was rejected because it was a microcap."}]


def test_answer_text_reads_recall_rows():
    assert memory.answer_text(AETHER) == "Aether Holdings was rejected because it was a microcap."
    assert memory.answer_text("plain") == "plain"
    assert memory.answer_text(None) == ""


def test_only_answers_naming_the_peer_count():
    assert memory.names_company(memory.answer_text(AETHER), "Aether Holdings, Inc.")
    assert not memory.names_company(memory.answer_text(NO_ANSWER), "CoreWeave, Inc.")


def _recall_with(monkeypatch, rows):
    async def fake_recall(company):
        return memory.answer_text(rows)

    monkeypatch.setattr(memory, "_configured", lambda: True)
    monkeypatch.setattr(memory, "_cognee_recall", fake_recall)


def test_no_answer_from_cognee_adds_no_note(monkeypatch):
    _recall_with(monkeypatch, NO_ANSWER)
    assert asyncio.run(memory.recall_rejection(Store(), "CoreWeave, Inc.")) == ""


def test_cognee_answer_naming_the_peer_becomes_the_note(monkeypatch):
    _recall_with(monkeypatch, AETHER)
    note = asyncio.run(memory.recall_rejection(Store(), "Aether Holdings, Inc."))
    assert note == "Aether Holdings was rejected because it was a microcap."


def test_remember_saves_to_mongo_and_does_not_wait_for_cognee(monkeypatch):
    started = []

    async def slow_remember(text):
        started.append(text)
        await asyncio.sleep(60)

    monkeypatch.setattr(memory, "_configured", lambda: True)
    monkeypatch.setattr(memory, "_cognee_remember", slow_remember)
    store = Store()

    async def run():
        await asyncio.wait_for(memory.remember_rejection(store, "Aether Holdings, Inc.", "microcap"), 1)
        await asyncio.sleep(0)
        for task in list(memory._pending):
            task.cancel()

    asyncio.run(run())
    assert store.memories()[0]["reason"] == "microcap"
    assert started == ["Rejected IPO peer Aether Holdings, Inc. because microcap"]
