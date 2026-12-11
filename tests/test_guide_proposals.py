"""Guides proposed from a chat (guide_proposals, POST /guides/proposals): the inbox's rules, the pinned PDF, filing
from /review only, the waiting cards linked once it's filed, the guide's status, the topic vocabulary, and tags on
searched cards."""
import asyncio
import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mnemosyne import guide_proposals as gp
from mnemosyne import guides, learner
from mnemosyne.api import create_app
from mnemosyne.config import Settings
from mnemosyne.ledger import db
from test_guides import Core
from test_service import APPROVE, PROPOSE, bearer, card

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 11, 20)
PDF = b"%PDF-1.7\n% why light\n"
MANIFEST: dict[str, Any] = {
    "slug": "why-light", "title": "Why Light Moves at c", "deck": "Why-Light", "courses": ["PHYS221"],
    "sections": [{"n": 1, "name": "Inertia vs stiffness", "page": 3, "notes": [11, 12]},
                 {"n": 2, "name": "The Lagrangian", "page": 5, "notes": [13]}]}


@pytest.fixture
def place(tmp_path: Path) -> tuple[sqlite3.Connection, Path]:
    con = db.connect(tmp_path / "helios.db")
    db.migrate(con)
    inbox = tmp_path / "Sources" / ".inbox"
    inbox.mkdir(parents=True)
    (inbox / "why-light.pdf").write_bytes(PDF)
    return con, inbox


def test_the_inbox_takes_only_a_pdf_sitting_in_it(place: tuple[sqlite3.Connection, Path]) -> None:
    _, inbox = place
    assert gp.inbox_file(inbox, "why-light.pdf") == inbox / "why-light.pdf"
    assert gp.inbox_file(inbox, ".inbox/why-light.pdf") == inbox / "why-light.pdf", "the prefix a chat adds is fine"
    (inbox / "filed").mkdir()
    (inbox / "filed" / "old.pdf").write_bytes(PDF)
    (inbox.parent / "secret.pdf").write_bytes(PDF)
    (inbox / "notes.txt").write_text("x", encoding="utf-8")
    for name, why in [("../secret.pdf", "name in"), ("filed/old.pdf", "name in"), ("notes.txt", "name in"),
                      ("..", "name in"), ("", "name in"), ("later.pdf", "Syncthing")]:
        with pytest.raises(gp.ProposalError, match=why):
            gp.inbox_file(inbox, name)
    try:
        (inbox / "link.pdf").symlink_to(inbox.parent / "secret.pdf")
    except OSError:
        return   # no symlinks without privileges on Windows
    with pytest.raises(gp.ProposalError, match="link"):
        gp.inbox_file(inbox, "link.pdf")


def test_a_proposal_pins_its_pdf_and_waits(place: tuple[sqlite3.Connection, Path]) -> None:
    con, inbox = place
    p, new = gp.propose(con, inbox, MANIFEST, "why-light.pdf", "first", TODAY)
    assert new and p.status == "waiting" and p.slug == "why-light" and p.size == len(PDF)
    assert p.view()["sections"] == [{"n": 1, "name": "Inertia vs stiffness", "page": 3, "notes": 2},
                                    {"n": 2, "name": "The Lagrangian", "page": 5, "notes": 1}]
    same, again = gp.propose(con, inbox, MANIFEST, "why-light.pdf", "first", TODAY)
    assert same.id == p.id and not again, "proposing the same guide twice is one proposal"
    assert gp.take(inbox, p) == PDF
    (inbox / "why-light.pdf").write_bytes(PDF + b"% edited\n")
    with pytest.raises(gp.ProposalError, match="changed after it was proposed"):
        gp.take(inbox, p)
    newer, made = gp.propose(con, inbox, MANIFEST, "why-light.pdf", "", TODAY)
    assert made and newer.id != p.id
    assert [x.id for x in gp.listed(con)] == [newer.id], "a newer proposal of the same guide replaces the waiting one"
    assert gp.get(con, p.id).status == "rejected"  # type: ignore[union-attr]


def test_bad_proposals_are_refused(place: tuple[sqlite3.Connection, Path]) -> None:
    con, inbox = place
    (inbox / "fake.pdf").write_bytes(b"<html>")
    with pytest.raises(gp.ProposalError, match="isn't a PDF"):
        gp.propose(con, inbox, MANIFEST, "fake.pdf", "", TODAY)
    with pytest.raises(guides.GuideError, match="slug"):
        gp.propose(con, inbox, {**MANIFEST, "slug": "Why Light"}, "why-light.pdf", "", TODAY)
    for i in range(gp.MAX_WAITING):
        gp.propose(con, inbox, {**MANIFEST, "slug": f"g{i}"}, "why-light.pdf", "", TODAY)
    with pytest.raises(gp.ProposalError, match="already waiting"):
        gp.propose(con, inbox, {**MANIFEST, "slug": "one-more"}, "why-light.pdf", "", TODAY)


class GuideCore(Core):
    """test_guides' deck fake, plus the notes that exist and their tags."""

    def __init__(self, notes: dict[int, list[str]]) -> None:
        super().__init__({"Core": 1}, {})
        self.notes = notes

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool == "anki_notes_search":
            wanted = {int(n) for n in arguments["query"].removeprefix("nid:").split(",")}
            return {"items": [{"id": n} for n in sorted(wanted & set(self.notes))], "has_more": False}
        if tool == "anki_notes_get":
            return {"id": arguments["note_id"], "tags": self.notes[arguments["note_id"]]}
        if tool == "anki_cards_search" and "deck:filtered" not in arguments["query"]:
            return {"items": [], "total": 4, "has_more": False}
        return await super().call(tool, arguments)


def client_for(tmp_path: Path, inbox: Path, core: Any) -> TestClient:
    (tmp_path / "propose").write_text(PROPOSE, encoding="utf-8")
    (tmp_path / "approve").write_text(APPROVE, encoding="utf-8")
    settings = Settings(ledger=tmp_path / "helios.db", repo=ROOT, propose_token_file=tmp_path / "propose",
                        approve_token_file=tmp_path / "approve", guide_inbox=inbox,
                        paperless_url="http://paperless.test:8000")
    return TestClient(create_app(settings, core=core, schedule=False))


def test_a_chat_proposes_and_only_aman_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inbox = tmp_path / "Sources" / ".inbox"
    inbox.mkdir(parents=True)
    (inbox / "why-light.pdf").write_bytes(PDF)
    client = client_for(tmp_path, inbox, GuideCore({11: [], 12: [], 13: []}))
    p, a = bearer(PROPOSE), bearer(APPROVE)

    bad = {**MANIFEST, "sections": [{"n": 1, "name": "One", "notes": [11, 99]}]}
    r = client.post("/guides/proposals", json={"manifest": bad, "pdf": "why-light.pdf"}, headers=p)
    assert r.status_code == 400 and "99" in r.text, "a section may only name notes that exist"
    r = client.post("/guides/proposals", json={"manifest": MANIFEST, "pdf": "../x.pdf"}, headers=p)
    assert r.status_code == 400

    r = client.post("/guides/proposals", json={"manifest": MANIFEST, "pdf": "why-light.pdf", "note": "from chat"},
                    headers=p)
    assert r.status_code == 200 and r.json()["new"] and r.json()["status"] == "waiting"
    pid = r.json()["id"]

    # A card proposed for the guide before it's filed links to it once it is
    c = card("Wave speed from stiffness and inertia", tags=["src::guide::why-light::s1", "topic::physics::em::waves",
                                                            "type::result"])
    c["fields"].update({"Source": "Why-Light guide p. 4, §1.4", "SourceLink": "{doc}"})
    assert client.post("/inbox", json={"payload": {"source": {"kind": "chat", "ref": "guide why-light"},
                                                   "cards": [c]}}, headers=p).status_code == 200

    # The propose token can't see the queue, the PDF, or decide
    assert client.get("/guides/proposals", headers=p).status_code == 401
    assert client.get(f"/guides/proposals/{pid}/pdf", headers=p).status_code == 401
    assert client.post(f"/guides/proposals/{pid}/decision", json={"action": "file"}, headers=p).status_code == 401

    queue = client.get("/review/queue", headers=a).json()
    assert [g["id"] for g in queue["guides"]] == [pid]
    assert client.get(f"/guides/proposals/{pid}/pdf", headers=a).content == PDF

    filed: list[bytes] = []

    async def fake_file(svc: Any, g: guides.Guide, pdf: bytes) -> dict[str, Any]:
        filed.append(pdf)
        return {"document": 597, "unchanged": False, "replaced": []}

    monkeypatch.setattr(guides, "file", fake_file)
    client.app.state.mn.pipeline = object()  # type: ignore[attr-defined]
    r = client.post(f"/guides/proposals/{pid}/decision", json={"action": "file"}, headers=a)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "filed" and out["doc_id"] == 597 and filed == [PDF]
    assert out["deck"] == "~Guide::Why-Light" and "~Guide::Why-Light::1 Inertia vs stiffness" in out["decks"]["built"]
    assert out["linked_cards"] == 1 and out["pdf"] == ".inbox/filed/why-light.pdf"
    assert (inbox / "filed" / "why-light.pdf").exists() and not (inbox / "why-light.pdf").exists()
    con = client.app.state.mn.con  # type: ignore[attr-defined]
    link = json.loads(con.execute("SELECT fields_json FROM card_draft").fetchone()[0])["SourceLink"]
    assert link == "http://paperless.test:8000/api/documents/597/preview/#page=4"
    assert client.post(f"/guides/proposals/{pid}/decision", json={"action": "file"}, headers=a).status_code == 409

    status = client.get("/guides/why-light/status", headers=p).json()
    assert status["doc_id"] == 597 and status["waiting_review"] == 1
    assert [s["waiting_review"] for s in status["sections"]] == [1, 0]


def test_a_rejected_guide_files_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inbox = tmp_path / "Sources" / ".inbox"
    inbox.mkdir(parents=True)
    (inbox / "why-light.pdf").write_bytes(PDF)
    client = client_for(tmp_path, inbox, GuideCore({11: [], 12: [], 13: []}))
    pid = client.post("/guides/proposals", json={"manifest": MANIFEST, "pdf": "why-light.pdf"},
                      headers=bearer(PROPOSE)).json()["id"]

    async def no_file(*_: Any) -> dict[str, Any]:
        raise AssertionError("rejected: nothing is filed")

    monkeypatch.setattr(guides, "file", no_file)
    a = bearer(APPROVE)
    assert client.post(f"/guides/proposals/{pid}/decision", json={"action": "reject"}, headers=a).json() == \
        {"status": "rejected"}
    assert client.get("/review/queue", headers=a).json()["guides"] == []
    assert (inbox / "why-light.pdf").exists(), "the file stays where the chat left it"
    assert client.get("/guides", headers=bearer(PROPOSE)).json() == []


def test_the_topic_vocabulary_is_served(tmp_path: Path) -> None:
    client = client_for(tmp_path, tmp_path, GuideCore({}))
    out = client.get("/topics", headers=bearer(PROPOSE)).json()
    assert "topic::physics::em::waves" in out["topic"] and all(t.startswith("principle::") for t in out["principle"])
    assert out["principle"] and isinstance(out["aliases"], dict)


def test_searched_cards_carry_their_tags() -> None:
    class C:
        async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
            if tool == "anki_cards_search":
                return {"items": [{"id": 5}, {"id": 6}], "total": 2}
            if tool == "anki_cards_get":
                return {"id": arguments["card_id"], "note_id": 50, "fields": [{"name": "Front", "value": "q"},
                                                                               {"name": "Back", "value": "a"}]}
            assert tool == "anki_notes_get" and arguments["note_id"] == 50
            self.notes = getattr(self, "notes", 0) + 1
            return {"tags": ["src::guide::why-light::s1", "topic::physics::em::waves"]}

    core: Any = C()
    out = asyncio.run(learner.search(core, "waves"))
    assert [c["tags"] for c in out["cards"]] == [["src::guide::why-light::s1", "topic::physics::em::waves"]] * 2
    assert core.notes == 1, "one read per note, not per card"
