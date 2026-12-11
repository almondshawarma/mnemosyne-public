"""The source watch (watch.py), against its acceptance check (docs/design/source-watch.md, A1-A10)."""
import asyncio
import hashlib
import sqlite3
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pymupdf  # pyright: ignore[reportMissingTypeStubs]
import pytest
import yaml
from fastapi.testclient import TestClient

from mnemosyne import watch
from mnemosyne.api import create_app
from mnemosyne.cards import Schema
from mnemosyne.config import Settings
from mnemosyne.ingest import books
from mnemosyne.ledger import db
from test_service import APPROVE, PROPOSE, bearer

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 5)
WRITES = {"anki_notes_upsert", "anki_notes_update_fields", "anki_notes_add_tags", "anki_notes_remove_tags",
          "anki_cards_suspend", "anki_cards_unsuspend"}
FIELDS = ["Front", "Back", "SpeakFront", "SpeakBack", "AudioFront", "AudioBack", "Elaboration", "Reverse", "Source",
          "SourceLink", "MnemosyneID"]


@pytest.fixture
def con(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "h.db")
    db.migrate(c)
    yield c
    c.close()


class Notes:
    """anki-core's read tools over a few notes, found by exact search; records every tool called."""

    def __init__(self, found: dict[str, list[int]]) -> None:
        self.found = found
        self.log: list[str] = []
        self.tagged: list[dict[str, Any]] = []
        self.upserted: list[dict[str, Any]] = []

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.log.append(tool)
        if tool == "anki_notes_search":
            return {"items": [{"id": i} for i in self.found.get(arguments["query"], [])], "has_more": False}
        if tool == "anki_notes_get":
            nid = int(arguments["note_id"])
            values = {"Front": f"card {nid}", "Back": "answer", "SpeakFront": f"card {nid}", "SpeakBack": "answer",
                      "MnemosyneID": f"mid-{nid}"}
            return {"id": nid, "note_type_name": "M-Basic", "tags": ["topic::nuclear::regulation"],
                    "card_ids": [nid * 10], "fields": [{"name": n, "value": values.get(n, "")} for n in FIELDS]}
        if tool == "anki_cards_get":
            return {"id": arguments["card_id"], "deck_name": "Core"}
        if tool == "anki_notes_add_tags":
            self.tagged.append(arguments)
            return {"state": "committed"}
        raise AssertionError(tool)

    async def upsert(self, notes: list[dict[str, Any]], idempotency_key: str) -> dict[str, Any]:
        self.log.append("anki_notes_upsert")
        self.upserted += notes
        return {"result": {"notes": [], "updated": len(notes)}}

    async def status(self) -> dict[str, Any]:
        return {}


class Vault:
    def __init__(self, fail: bool = False) -> None:
        self.versions: list[tuple[int, bytes, str, str | None]] = []
        self.fail = fail

    async def new_version(self, doc_id: int, pdf: bytes, filename: str, label: str | None = None) -> str:
        if self.fail:
            raise RuntimeError("paperless down")
        self.versions.append((doc_id, pdf, filename, label))
        return "task-1"


def web(routes: dict[str, Callable[[httpx.Request], httpx.Response]], seen: list[httpx.Request]) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        for prefix, reply in routes.items():
            if str(request.url).startswith(prefix):
                return reply(request)
        return httpx.Response(404)
    return httpx.MockTransport(handle)


def cfg(*sources: watch.Source, facts: tuple[watch.Fact, ...] = ()) -> watch.Config:
    return watch.Config("mnemosyne-source-watch/1.0 (self-hosted study tool)", 0.0, 3, sources, facts)


def pdf(sections: dict[str, str]) -> bytes:
    """One page per section, each bookmarked with its number and title, like the CFR renders."""
    doc: Any = pymupdf.open()  # pyright: ignore[reportUnknownMemberType]
    toc: list[list[Any]] = []
    for i, (title, text) in enumerate(sections.items(), 1):
        page = doc.new_page()
        page.insert_text((72, 72), f"{title}\n{text}")
        toc.append([1, title, i])
    doc.set_toc(toc)
    out = bytes(doc.tobytes())
    doc.close()
    return out


def run(w: watch.Watch, **kw: Any) -> dict[str, Any]:
    return asyncio.run(watch.run(w, TODAY, **kw))


def count(con: sqlite3.Connection, table: str) -> int:
    return int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


# ---------- A1: the registry ----------

def test_every_t14_source_is_registered() -> None:
    c = watch.Config.load(ROOT / "config" / "watch.yaml")
    keys = {s.key for s in c.sources}
    t14 = {"nrc-fusion-rule", "pe-nuclear-spec", "nqa-1", "nfpa-70e", "npr-7123", "iter-pcdh", "iter-codac", "nasa-se", "fe-other-spec", "fe-mechanical-spec",
           "fe-handbook", "pe-nuc-handbook", "nrc-pe-guides", "texas-pe-rules", "nspe-code", "cfr-10-50", "mit-16842",
           "mit-2214", "doe-hdbk-1019"}
    cfr = {f"cfr-10-{p}" for p in (19, 20, 21, 30, 40, 50, 51, 52, 53, 54, 55, 61, 62, 70, 71, 72, 100, 150, 835)} | {"cfr-40-261"}
    tac = {f"tac-289-{n}" for n in (201, 202, 229, 231)}
    assert t14 | cfr | tac <= keys, sorted((t14 | cfr | tac) - keys)
    catalog = books.load(ROOT / "config" / "books.yaml")
    for s in c.sources:
        assert s.book is None or s.book in catalog, f"{s.key}: no book {s.book} in books.yaml"
        assert s.detector == "reminder" or s.baseline, f"{s.key} has no baseline"
        assert s.every >= 7 or s.detector == "reminder", f"{s.key}: polled more than weekly"
    assert all(f.every > 0 for f in c.facts)
    raw = yaml.safe_load((ROOT / "config" / "watch.yaml").read_text(encoding="utf-8"))
    assert "@" not in raw["user_agent"] and "Aman" not in raw["user_agent"], "the User-Agent names no person"


def test_a_bad_registry_entry_is_refused(tmp_path: Path) -> None:
    p = tmp_path / "w.yaml"
    p.write_text("sources:\n  - {key: x, name: X, detector: ecfr, every: 7}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="needs title, part"):
        watch.Config.load(p)


# ---------- A3: a section changes; only its cards are listed ----------

def test_a_book_section_change_lists_its_cards_and_no_others(con: sqlite3.Connection, tmp_path: Path) -> None:
    old = pdf({"1.1 Scope": "applies to all", "1.2 Limits": "50 mSv a year", "2.1 Records": "keep three years"})
    new = pdf({"1.1 Scope": "applies to all", "1.2 Limits": "20 mSv a year", "2.1 Records": "keep three years"})
    (tmp_path / "old.pdf").write_bytes(old)
    book = books.Book("fx", "FX", "FX", 1, "fx", None, ())
    src = watch.Source("fx", "Fixture rules", "file", 30, baseline=hashlib.sha256(old).hexdigest(),
                       url="https://rules.example/fx.pdf", book="fx")
    notes = Notes({"tag:watch::fx": [13], "tag:src::book::fx::s1-2": [11], "tag:src::book::fx::s1-2-*": [14],
                   "tag:src::book::fx::ch1": [15], "tag:src::book::fx::s1-1": [12], "tag:src::book::fx::s2-1": [16]})
    seen: list[httpx.Request] = []
    w = watch.Watch(con, cfg(src), notes, None, tmp_path / "stage", {"fx": book},
                    lambda k: (book, tmp_path / "old.pdf") if k == "fx" else None,
                    web({"https://rules.example/fx.pdf": lambda r: httpx.Response(200, content=new)}, seen))
    out = run(w)
    assert [c["sections"] for c in out["changed"]] == [["1.2"]]
    listed = {int(r[0]) for r in con.execute("SELECT note_id FROM watch_review")}
    assert listed == {11, 13, 14, 15}, "its section, subsections, chapter readings, and the watch tag; not 1.1 or 2.1"
    ev = con.execute("SELECT * FROM watch_event").fetchone()
    assert ev["kind"] == "change" and ev["cards_listed"] == 1
    assert "staged at media/sources/fx/" in ev["kept"] and (tmp_path / "stage" / "fx").is_dir(), "A8: new copy kept"
    assert not WRITES & set(notes.log), "A5: a run never writes to Anki"
    assert seen[0].headers["User-Agent"].startswith("mnemosyne-source-watch"), "A7"


# ---------- A4: no false alarms ----------

def test_a_failed_poll_is_never_a_change(con: sqlite3.Connection) -> None:
    src = watch.Source("fx", "Fixture", "file", 7, baseline="abc", url="https://down.example/fx.pdf")
    replies = iter([httpx.Response(503), httpx.Response(404), httpx.Response(200, content=b"")])
    seen: list[httpx.Request] = []
    w = watch.Watch(con, cfg(src), Notes({}), transport=web({"https://down.example": lambda r: next(replies)}, seen))
    for k in range(3):
        out = run(w, at=datetime.now(UTC) + timedelta(days=10 * k))
        assert out["failed"] and not out["changed"]
    assert count(con, "watch_event") == 0
    row = watch.state(con, "fx")
    assert row is not None and row["failures"] == 3 and row["version"] is None
    assert watch.weekly(con, cfg(src), "2026-01-01")["failing"][0]["key"] == "fx", "flagged in the weekly audit"
    assert watch.outbox(con, "/review#sources") == [], "never on Telegram"


def test_a_redesigned_page_is_a_failure_not_a_change(con: sqlite3.Connection) -> None:
    src = watch.Source("pe", "PE spec", "link", 30, baseline="/PE-Nuclear-2027.pdf", page="https://ncees.example/pe",
                       pattern=r"[^\"]*PE-Nuclear[^\"]*\.pdf")
    w = watch.Watch(con, cfg(src), Notes({}), transport=web(
        {"https://ncees.example/pe": lambda r: httpx.Response(200, text="<html>new site, no links</html>")}, []))
    out = run(w)
    assert out["failed"] and not out["changed"] and count(con, "watch_event") == 0


def test_same_bytes_under_a_new_etag_is_no_change_and_polls_are_conditional(con: sqlite3.Connection) -> None:
    body = b"%PDF-1.4 the same rules"
    src = watch.Source("fx", "Fixture", "file", 7, baseline=hashlib.sha256(body).hexdigest(),
                       url="https://rules.example/fx.pdf")
    replies = iter([httpx.Response(200, content=body, headers={"ETag": '"v1"'}),
                    httpx.Response(200, content=body, headers={"ETag": '"v2"'}),
                    httpx.Response(304)])
    seen: list[httpx.Request] = []
    w = watch.Watch(con, cfg(src), Notes({}), transport=web({"https://rules.example": lambda r: next(replies)}, seen))
    for k in range(3):
        assert run(w, at=datetime.now(UTC) + timedelta(days=8 * k))["unchanged"] == 1
    assert count(con, "watch_event") == 0
    assert "If-None-Match" not in seen[0].headers and seen[1].headers["If-None-Match"] == '"v1"'
    assert seen[2].headers["If-None-Match"] == '"v2"'


def test_a_source_is_polled_only_when_due_and_backs_off_after_failures(con: sqlite3.Connection) -> None:
    src = watch.Source("fx", "Fixture", "file", 30, baseline="abc", url="https://down.example/fx.pdf")
    seen: list[httpx.Request] = []
    w = watch.Watch(con, cfg(src), Notes({}), transport=web({"https://down.example": lambda r: httpx.Response(500)},
                                                            seen))
    start = datetime.now(UTC)
    run(w, at=start)
    run(w, at=start + timedelta(days=1))
    assert len(seen) == 1, "not again the next day"
    row = watch.state(con, "fx")
    assert row is not None and watch.due(row, 30, datetime.fromisoformat(row["checked_at"]) + timedelta(days=2))


# ---------- detectors that name what changed ----------

def ecfr_versions(*dates: tuple[str, str]) -> Callable[[httpx.Request], httpx.Response]:
    return lambda r: httpx.Response(200, json={"content_versions": [
        {"amendment_date": d, "identifier": sec, "name": f"§ {sec} A section."} for d, sec in dates]})


def test_an_ecfr_amendment_names_its_sections(con: sqlite3.Connection) -> None:
    src = watch.Source("cfr-10-20", "10 CFR 20", "ecfr", 7, baseline="2026-10-05", title=10, part="20",
                       book="cfr-20")
    book = books.Book("cfr-20", "10 CFR 20", "10 CFR 20", 78, "cfr-20", None, ())
    notes = Notes({"tag:src::book::cfr-20::s20-1201": [5], "tag:src::book::cfr-20::s20-1003": [6]})
    w = watch.Watch(con, cfg(src), notes, catalog={"cfr-20": book}, transport=web({
        "https://www.ecfr.gov/api/versioner/v1/versions/title-10.json": ecfr_versions(
            ("2025-01-01", "20.1003"), ("2026-10-05", "20.1301"), ("2026-12-01", "20.1201"),
            ("2027-03-01", "20.2402"))}, []))
    out = run(w)
    assert out["changed"] == [{"key": "cfr-10-20", "old": "2026-10-05", "new": "2026-12-01", "sections": ["20.1201"]}]
    assert {int(r[0]) for r in con.execute("SELECT note_id FROM watch_review")} == {5}
    ev = con.execute("SELECT * FROM watch_event").fetchone()
    assert "cfr_pdf.py" in ev["kept"], "eCFR parts are re-rendered on the laptop"
    assert run(w, only="cfr-10-20")["unchanged"] == 1, "the new version is now the one held"


def test_the_final_fusion_rule_is_kept_as_a_new_paperless_version(con: sqlite3.Connection) -> None:
    src = watch.Source("nrc-fusion-rule", "NRC fusion rule", "federal-register", 7, baseline="2026-03865",
                       rin="3150-AL00", paperless=730)
    docs = [{"document_number": "2027-01234", "type": "Rule", "publication_date": "2027-06-01",
             "title": "Regulatory Framework for Fusion Machines", "html_url": "https://fr.example/final",
             "pdf_url": "https://www.govinfo.gov/final.pdf"},
            {"document_number": "2026-03865", "type": "Proposed Rule", "publication_date": "2026-02-26"}]
    vault = Vault()
    notes = Notes({"tag:watch::nrc-fusion-rule": [21, 22]})
    w = watch.Watch(con, cfg(src), notes, vault, transport=web({
        "https://www.federalregister.gov": lambda r: httpx.Response(200, json={"results": docs}),
        "https://www.govinfo.gov/final.pdf": lambda r: httpx.Response(200, content=b"%PDF final rule")}, []))
    out = run(w)
    assert out["changed"][0]["new"] == "2027-01234"
    assert vault.versions == [(730, b"%PDF final rule", "final.pdf", "watch 2026-12-05 2027-01234")]
    [item] = watch.outbox(con, "http://mn/review#sources")
    assert item["batch_id"].startswith("watch:")
    assert "Rule 2027-06-01" in item["text"] and "2 cards rest on it" in item["text"]
    assert "Paperless #730" in item["text"]


def test_a_refused_paperless_copy_still_raises_the_change(con: sqlite3.Connection) -> None:
    src = watch.Source("nspe", "NSPE Code", "file", 365, baseline="old", url="https://nspe.example/code.pdf",
                       paperless=728)
    w = watch.Watch(con, cfg(src), Notes({}), Vault(fail=True), transport=web(
        {"https://nspe.example": lambda r: httpx.Response(200, content=b"%PDF new code")}, []))
    run(w)
    assert "NOT kept" in con.execute("SELECT kept FROM watch_event").fetchone()[0]


def test_a_first_poll_without_a_baseline_raises_nothing(con: sqlite3.Connection) -> None:
    src = watch.Source("v", "NPR 7123.1", "version", 30, page="https://nodis.example/npr", pattern=r"7123\.1([A-Z])")
    w = watch.Watch(con, cfg(src), Notes({}), transport=web(
        {"https://nodis.example": lambda r: httpx.Response(200, text="NPR 7123.1D and NPR 7123.1C")}, []))
    assert run(w)["baselined"] == 1 and count(con, "watch_event") == 0
    row = watch.state(con, "v")
    assert row is not None and row["version"] == "D"


# ---------- A6: dry run ----------

def test_a_dry_run_reports_and_writes_nothing(con: sqlite3.Connection) -> None:
    src = watch.Source("nspe", "NSPE Code", "file", 365, baseline="old", url="https://nspe.example/code.pdf",
                       paperless=728)
    fact = watch.Fact("lifetime", "Neutron lifetime ≈880 s", 365, "nid:1")
    vault, notes = Vault(), Notes({"tag:watch::nspe": [1]})
    w = watch.Watch(con, cfg(src, facts=(fact,)), notes, vault, transport=web(
        {"https://nspe.example": lambda r: httpx.Response(200, content=b"%PDF new code")}, []))
    out = run(w, dry_run=True)
    assert out["changed"][0]["key"] == "nspe" and out["dry_run"]
    assert all(count(con, t) == 0 for t in ("watch_state", "watch_event", "watch_review"))
    assert vault.versions == [] and notes.log == []


# ---------- A5: decisions ----------

def test_keep_edit_and_retire_and_the_change_closes(con: sqlite3.Connection) -> None:
    src = watch.Source("nspe", "NSPE Code", "file", 365, baseline="old", url="https://nspe.example/code.pdf")
    notes = Notes({"tag:watch::nspe": [1, 2, 3]})
    w = watch.Watch(con, cfg(src), notes, transport=web(
        {"https://nspe.example": lambda r: httpx.Response(200, content=b"%PDF new code")}, []))
    run(w)
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    ids = [int(r[0]) for r in con.execute("SELECT id FROM watch_review ORDER BY note_id")]
    kept = asyncio.run(watch.decide(con, notes, schema, ids[0], "keep", "test"))  # type: ignore[arg-type]
    assert kept["status"] == "kept" and notes.tagged == [] and notes.upserted == []
    with pytest.raises(ValueError, match="needs the new fields"):
        asyncio.run(watch.decide(con, notes, schema, ids[1], "edit", "test"))  # type: ignore[arg-type]
    edited = asyncio.run(watch.decide(con, notes, schema, ids[1], "edit", "test",  # type: ignore[arg-type]
                                      fields={"Back": r"canon \(x<1\)"}))
    assert edited["status"] == "edited" and notes.upserted[0]["fields"]["Back"] == r"canon \(x\lt 1\)"
    assert notes.upserted[0]["fields"]["Front"] == "card 2", "an edit keeps the other fields"
    retired = asyncio.run(watch.decide(con, notes, schema, ids[2], "retire", "test"))  # type: ignore[arg-type]
    assert retired["event_closed"] and notes.tagged[0]["tags"] == [watch.RETIRED]
    assert con.execute("SELECT status FROM watch_event").fetchone()[0] == "closed"
    again = asyncio.run(watch.decide(con, notes, schema, ids[2], "retire", "test"))  # type: ignore[arg-type]
    assert again["already"] and len(notes.tagged) == 1


# ---------- A10: drifting facts ----------

def test_a_fact_comes_due_after_its_interval_and_closes_when_rechecked(con: sqlite3.Connection) -> None:
    fact = watch.Fact("us-nuclear-share", "Share of US electricity from nuclear ≈19%", 365, "nid:42", "EIA")
    notes = Notes({"nid:42": [42]})
    w = watch.Watch(con, cfg(facts=(fact,)), notes)
    assert run(w)["baselined"] == 1 and count(con, "watch_event") == 0, "registered today: due in a year"
    assert run(w, at=datetime.now(UTC) + timedelta(days=200))["due"] == []
    out = run(w, at=datetime.now(UTC) + timedelta(days=366))
    assert out["due"] == ["us-nuclear-share"]
    assert run(w, at=datetime.now(UTC) + timedelta(days=367))["due"] == [], "one open recheck at a time"
    [item] = watch.outbox(con, "/review#sources")
    assert "Time to recheck" in item["text"] and "EIA" in item["text"] and "1 card rest on it" in item["text"]
    weekly = watch.weekly(con, cfg(facts=(fact,)), "2026-01-01")
    assert weekly["due_for_recheck"][0]["cards"] == 1
    assert watch.rechecked(con, "us-nuclear-share", "test")
    assert watch.events(con, "open") == []
    assert not watch.rechecked(con, "us-nuclear-share", "test")


def test_a_change_waits_for_its_cards_when_anki_core_is_down(con: sqlite3.Connection) -> None:
    class Down(Notes):
        async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
            raise RuntimeError("anki-core unreachable")

    src = watch.Source("nspe", "NSPE Code", "file", 365, baseline="old", url="https://nspe.example/code.pdf")
    w = watch.Watch(con, cfg(src), Down({}), transport=web(
        {"https://nspe.example": lambda r: httpx.Response(200, content=b"%PDF new code")}, []))
    run(w)
    assert con.execute("SELECT cards_listed FROM watch_event").fetchone()[0] == 0
    assert watch.outbox(con, "/r") == [], "held back a day for the cards"
    w.core = Notes({"tag:watch::nspe": [7]})
    run(w, at=datetime.now(UTC) + timedelta(days=1))
    assert [int(r[0]) for r in con.execute("SELECT note_id FROM watch_review")] == [7]
    assert "1 card rest on it" in watch.outbox(con, "/r")[0]["text"]


# ---------- the api: Telegram test (A11's rehearsal), the review page, the weekly audit ----------

def test_the_test_notice_goes_out_once_and_the_pages_carry_the_watch(tmp_path: Path) -> None:
    (tmp_path / "propose").write_text(PROPOSE)
    (tmp_path / "approve").write_text(APPROVE)
    settings = Settings(ledger=tmp_path / "helios.db", repo=ROOT, propose_token_file=tmp_path / "propose",
                        approve_token_file=tmp_path / "approve")
    client = TestClient(create_app(settings, core=None, con=db.connect(settings.ledger), schedule=False))
    auth = bearer(APPROVE)
    eid = client.post("/sources/test", headers=auth).json()["event"]
    out = client.get("/telegram/outbox", headers=auth).json()
    [item] = [o for o in out if o["batch_id"] == f"watch:{eid}"]
    assert "Source watch test" in item["text"]
    assert client.post("/telegram/sent", json={"batch_id": item["batch_id"], "message_ref": "9"},
                       headers=auth).status_code == 200
    assert all(o["batch_id"] != item["batch_id"] for o in client.get("/telegram/outbox", headers=auth).json())
    listing = client.get("/sources", headers=auth).json()
    assert listing["events"] == [] and {s["key"] for s in listing["sources"]} >= {"nrc-fusion-rule", "neutron-lifetime"}
    assert client.get("/sources", headers=bearer(PROPOSE)).status_code in (401, 403), "approve token only"
    assert client.post("/sources/run?only=nope", headers=auth).status_code == 404
    assert client.post("/sources/nope/rechecked", headers=auth).status_code == 404
    assert "sources" in client.get("/review/queue", headers=auth).json()
    week = client.get("/weekly", headers=auth).json()
    assert week["sources"]["watched"] >= 30


def test_every_fusion_source_is_registered() -> None:
    """The fusion reading list's living sources (docs/sources/fusion-reading-list.md) are watched."""
    c = watch.Config.load(ROOT / "config" / "watch.yaml")
    keys = {s.key for s in c.sources}
    assert {"iter-ebh", "iter-reports", "doe-fusion-roadmap", "iaea-wfo", "iaea-fusion-safety",
            "fusion-programme-plans", "nrc-fusion-rule"} <= keys
