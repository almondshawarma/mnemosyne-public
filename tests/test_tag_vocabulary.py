"""Tags outside config/topics.yaml (canon 22): a chat proposal gets them back in `invalid`; a pipeline's card is held."""
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mnemosyne.api import create_app
from mnemosyne.cards import Payload, Schema, vocabulary
from mnemosyne.config import Settings
from mnemosyne.inbox import Verdict, propose
from mnemosyne.ledger import db, store

ROOT = Path(__file__).resolve().parent.parent
TOPICS = ROOT / "config" / "topics.yaml"
PROPOSE = "p-token"


def card(front: str, *tags: str) -> dict[str, Any]:
    return {"note_type": "M-Basic", "deck": "Core", "mode": "visual",
            "fields": {"Front": front, "Back": "an answer", "Elaboration": "", "Source": "chat", "SourceLink": ""},
            "tags": ["course::metis::unpacked", "type::fundamental", "src::chat", *tags]}


def payload(*cards: dict[str, Any]) -> dict[str, Any]:
    return {"source": {"kind": "chat"}, "cards": list(cards)}


@pytest.fixture
def schema() -> Schema:
    return Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml", TOPICS)


@pytest.fixture
def con(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "helios.db")
    db.migrate(c)
    yield c
    c.close()


def test_the_vocabulary_has_every_path_and_the_principles() -> None:
    vocab = vocabulary(TOPICS)
    assert {"topic::computing", "topic::computing::testing", "topic::computing::testing::pytest"} <= vocab
    assert any(t.startswith("principle::") for t in vocab)
    assert "topic::computing::made-up" not in vocab


def test_conventions_are_tags_by_side_not_by_choice(schema: Schema) -> None:
    vocab = vocabulary(TOPICS)
    assert {"convention::work::by-system", "convention::work::on-system", "convention::phasor::e-jwt"} <= vocab
    assert "convention::work" not in vocab, "the choice alone names no convention"
    c = Payload.model_validate(payload(card("x", "convention::work::by-system", "convention::work::sideways"))).cards[0]
    [problem] = schema.tag_problems(c)
    assert problem.endswith(": convention::work::sideways"), "the side it names isn't listed"


def test_a_chat_proposal_gets_a_made_up_tag_back_in_invalid(tmp_path: Path) -> None:
    (tmp_path / "propose").write_text(PROPOSE)
    (tmp_path / "approve").write_text("a-token")
    settings = Settings(ledger=tmp_path / "helios.db", repo=ROOT, propose_token_file=tmp_path / "propose",
                        approve_token_file=tmp_path / "approve")
    client = TestClient(create_app(settings, schedule=False))
    body = {"payload": payload(card("kept", "topic::computing::testing::pytest"),
                               card("refused", "topic::computing::made-up")), "origin": "chat"}
    out = client.post("/inbox", json=body, headers={"Authorization": f"Bearer {PROPOSE}"}).json()
    assert out["created"] == 1
    assert [i["index"] for i in out["invalid"]] == [1]
    [reason] = out["invalid"][0]["problems"]
    assert "not in config/topics.yaml" in reason and "topic::computing::made-up" in reason


def test_a_pipeline_card_with_a_made_up_tag_is_held_not_dropped(con: sqlite3.Connection, schema: Schema) -> None:
    approve_all = lambda _i, _c: Verdict(approved=True)
    p = Payload.model_validate(payload(card("generated", "topic::computing::made-up")))
    result = propose(con, schema, p, "paperless", approve_all)
    assert result.invalid == [] and result.created == 1 and result.status == "pending"
    [draft] = store.batch_drafts(con, result.batch_id or "")
    assert draft.status == "pending" and "topic::computing::made-up" in (draft.review_reason or "")


def test_without_a_vocabulary_nothing_changes(con: sqlite3.Connection) -> None:
    bare = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    p = Payload.model_validate(payload(card("anything", "topic::computing::made-up")))
    assert propose(con, bare, p, "chat", unknown_tags="reject").invalid == []
