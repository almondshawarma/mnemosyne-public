"""metis's cards/inbox/ at 04:15: each payload proposed and held once; a second night proposes nothing."""
import asyncio
import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from mnemosyne import metis_inbox
from mnemosyne.api import create_app
from mnemosyne.cards import Payload, Schema
from mnemosyne.config import Settings
from mnemosyne.inbox import propose
from mnemosyne.ledger import db, store

ROOT = Path(__file__).resolve().parent.parent


def card(front: str, topic: str = "topic::computing::testing::pytest") -> dict[str, Any]:
    return {"note_type": "M-Basic", "deck": "Core", "mode": "visual",
            "fields": {"Front": front, "Back": r"\(x\)", "Elaboration": "", "Source": "chat", "SourceLink": ""},
            "tags": ["course::metis::unpacked", "type::fundamental", "src::chat", topic]}


@pytest.fixture
def con(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "helios.db")
    db.migrate(c)
    yield c
    c.close()


@pytest.fixture
def inbox(tmp_path: Path) -> Path:
    box = tmp_path / "metis" / "cards" / "inbox"
    box.mkdir(parents=True)
    (box / ".gitkeep").write_text("")
    (box / "2026-11-06-unpack-a.json").write_text(json.dumps({"source": {"kind": "chat"}, "cards": [card("a1"), card("a2")]}))
    (box / "2026-11-07-unpack-b.json").write_text(json.dumps({"source": {"kind": "chat"}, "cards": [
        card("b1"), card("b2", "topic::computing::made-up")]}))
    (box / "2026-11-08-broken.json").write_text("{not json")
    return box


def test_a_second_night_proposes_nothing(con: sqlite3.Connection, inbox: Path) -> None:
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml", ROOT / "config" / "topics.yaml")

    async def one(payload: Payload, origin: str) -> dict[str, object]:
        return propose(con, schema, payload, origin).summary()

    first = asyncio.run(metis_inbox.propose_all(inbox, one))
    assert first == {"files": 3, "created": 4, "skipped": 0, "rejected": 0, "unreadable": 1}
    batches = store.list_batches(con)
    assert len(batches) == 2 and all(b.status == "pending" for b in batches), "held, never approved"
    drafts = [d for b in batches for d in store.batch_drafts(con, b.id)]
    held = next(d for d in drafts if d.fields["Front"] == "b2")
    assert "topic::computing::made-up" in (held.review_reason or ""), "an unknown tag is held with the reason"

    second = asyncio.run(metis_inbox.propose_all(inbox, one))
    assert second == {"files": 3, "created": 0, "skipped": 2, "rejected": 0, "unreadable": 1}
    assert len(store.list_batches(con)) == 2


def test_the_nightly_step_reads_the_configured_inbox(tmp_path: Path, inbox: Path) -> None:
    settings = Settings(ledger=tmp_path / "app.db", repo=ROOT, metis_inbox=inbox)
    app = create_app(settings, schedule=False)
    state = app.state.mn
    asyncio.run(state.metis_cards())
    asyncio.run(state.metis_cards())
    assert len(store.list_batches(state.con)) == 2


def test_no_inbox_configured_is_a_no_op(tmp_path: Path) -> None:
    state = create_app(Settings(ledger=tmp_path / "app.db", repo=ROOT), schedule=False).state.mn
    asyncio.run(state.metis_cards())
    assert store.list_batches(state.con) == []
