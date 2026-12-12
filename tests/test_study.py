"""The study zone (study.py): blocks from the Helios calendar, files, and the log."""
from __future__ import annotations

import asyncio
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from mnemosyne import study

MIGRATION = Path(study.__file__).parent / "ledger" / "migrations" / "0034_study_log.sql"


@pytest.fixture()
def con() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE calendar_event (source_id TEXT, calendar TEXT, title TEXT, start TEXT, end TEXT,"
              " description TEXT, all_day TEXT, status TEXT)")
    c.executescript(MIGRATION.read_text(encoding="utf-8"))
    return c


def add(c: sqlite3.Connection, account: str, eid: str, title: str, start: str, end: str, **kw: str) -> None:
    c.execute("INSERT INTO calendar_event VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
              (f"{account}:cal@group:{eid}", kw.get("calendar", "Helios"), title, start, end,
               kw.get("description", ""), kw.get("all_day", "0"), kw.get("status", "confirmed")))


def test_blocks_once_per_event_with_course_and_minutes(con: sqlite3.Connection) -> None:
    for acct in ("personal", "work", "professional"):        # the sync stores a shared event once per account
        add(con, acct, "abc", "PHYS 207 · Final Push 1–2", "2026-12-02T11:30:00-06:00", "2026-12-02T12:55:00-06:00",
            description="Drill A timed.\n(Claude study block: move or change freely.)")
    add(con, "personal", "lunch", "Lunch + PHYS 221 cram", "2026-12-09T12:45:00-06:00", "2026-12-09T15:00:00-06:00")
    add(con, "personal", "obel", "homelab: delete old Docker copy", "2026-12-08T19:00:00-06:00", "2026-12-08T19:15:00-06:00")
    add(con, "personal", "x", "Class", "2026-12-02T09:10:00-06:00", "2026-12-02T10:00:00-06:00", calendar="Classes")
    add(con, "personal", "gone", "MEEN 221 · old", "2026-12-03T09:00:00-06:00", "2026-12-03T10:00:00-06:00",
        status="cancelled")
    got = study.blocks(con, "2026-12-01", "2026-12-11")
    assert [b["id"] for b in got] == ["abc", "obel", "lunch"]
    first = got[0]
    assert first["course"] == "PHYS207" and first["minutes"] == 85 and first["description"] == "Drill A timed."
    assert got[1]["course"] is None and got[2]["course"] == "PHYS221"


def test_log_and_totals(con: sqlite3.Connection) -> None:
    study.log(con, "session", "MEEN221", "b1", "2026-12-02T16:00:00Z", 88.4, "done", "92/100", "")
    study.log(con, "session", "MEEN221", None, None, 30, "partial", None, "")
    study.log(con, "miss", "MEEN221", "b1", None, 0, None, None, "Q9 three-pin member as a truss joint")
    with pytest.raises(ValueError):
        study.log(con, "nap", None, None, None, 0, None, None, "")
    rows = study.entries(con, "2000-01-01")
    assert len(rows) == 3 and study.totals(rows) == {"MEEN221": 118}


def preview(i: int) -> str:
    return f"http://p/api/documents/{i}/preview/"


def test_doc_links_open_the_pdf() -> None:
    assert study.doc_link(preview, {"label": "Set", "doc": 625})["url"] == "http://p/api/documents/625/preview/"
    assert study.doc_link(preview, {"label": "§3", "doc": 625, "page": 12})["url"] == "http://p/api/documents/625/preview/#page=12"
    assert study.doc_link(preview, {"label": "Cram", "url": "https://claude.ai/artifact/x"})["url"].endswith("/x")


def test_block_docs_name_what_a_block_links_to() -> None:
    linked = [(627, 12), (627, 12), (999, None)]
    got = study.block_docs("", linked, {627: "Final: the Professor's 33"}, preview)
    assert [d["label"] for d in got] == ["Final: the Professor's 33, p. 12", "Document 999"]
    assert got[0]["url"] == "http://p/api/documents/627/preview/#page=12"


def test_block_docs_take_the_name_the_description_gives() -> None:
    text = ("Drills, then the past final.\n\nOpen:\n· Drill A: http://p/api/documents/655/preview/#page=9\n"
            "· F25 questions: http://p/api/documents/657/preview/\nand http://p/documents/12/details\n"
            "· solutions: HW02: http://p/api/documents/630/preview/#page=42")
    got = study.block_docs(text, [(655, 9), (657, None), (12, None), (630, 42)],
                           {655: "Final Push", 657: "Past Final F25"}, preview)
    assert [(d["label"], d["of"]) for d in got] == [("Drill A", "Final Push, p. 9"), ("F25 questions", "Past Final F25"),
                                                    ("Document 12", "Document 12"),
                                                    ("solutions: HW02", "Document 630, p. 42")]


BLOCK = ("Block 1: §3.6, rebuild the separation; Practice 14, 22 cold.\n\n"
         "Cards (after the reading):\n"
         "· ~Exam::MATH309-Final-Exam::1 Separation of variables\n"
         "· ~Exam::MATH309-Final-Exam::2 Fourier series — new ones too\n"
         "· ~Exam::MATH309-Final-Exam\n\n"
         "Open:\n· Hold Cold: http://p/api/documents/645/preview/\n\nOffice hours Fri 9:30.")


def test_block_cards_read_the_decks_a_block_ends_in() -> None:
    got = study.block_cards(BLOCK)
    assert got["when"] == "after the reading"
    assert [(d["label"], d["note"]) for d in got["decks"]] == [
        ("1 Separation of variables", ""), ("2 Fourier series", "new ones too"), ("Whole deck", "")]
    assert got["decks"][1]["deck"] == "~Exam::MATH309-Final-Exam::2 Fourier series"
    assert study.block_cards("Drill A timed.\n\nOpen:\n· Drill A: http://p/x")["decks"] == []


def test_plain_drops_the_lists_the_page_shows_as_buttons() -> None:
    assert study.plain(BLOCK) == "Block 1: §3.6, rebuild the separation; Practice 14, 22 cold.\n\nOffice hours Fri 9:30."


def test_blocks_carry_their_cards(con: sqlite3.Connection) -> None:
    add(con, "personal", "m1", "MATH 309 · blocks 1–2", "2026-12-04T14:30:00-06:00", "2026-12-04T17:30:00-06:00",
        description=BLOCK + "\n\n(Claude study block: move or change freely.)")
    b = study.blocks(con, "2026-12-01", "2026-12-11")[0]
    assert len(b["cards"]["decks"]) == 3 and b["note"].endswith("Office hours Fri 9:30.")


def test_soon_decks_count_only_the_next_day_and_a_half() -> None:
    def blk(start: str, end: str, deck: str) -> dict[str, object]:
        return {"start": start, "end": end, "cards": {"decks": [{"deck": deck}]}}
    clock = datetime(2026, 12, 4, 19, 0, tzinfo=UTC)                     # 13:00 in Chicago
    got = study.soon_decks([blk("2026-12-04T08:30:00-06:00", "2026-12-04T11:30:00-06:00", "~A"),   # ended 1.5 h ago
                            blk("2026-12-04T14:30:00-06:00", "2026-12-04T17:30:00-06:00", "~B"),   # this afternoon
                            blk("2026-12-05T12:45:00", "2026-12-05T16:15:00", "~C"),               # no offset: UTC
                            blk("2026-12-07T08:30:00-06:00", "2026-12-07T10:00:00-06:00", "~D")], clock)
    assert got == ["~B", "~C"]


def test_deck_counts_ask_anki_core_once_per_deck_and_cache() -> None:
    asked: list[str] = []

    class FakeCore:
        async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
            assert tool == "anki_cards_search"
            asked.append(arguments["query"])
            if "~Broken" in arguments["query"]:
                raise RuntimeError("anki-core down")
            return {"total": 35 if "is:new" in arguments["query"] else 4}

    cache: dict[str, tuple[float, dict[str, int]]] = {}
    got = asyncio.run(study.deck_counts(FakeCore(), ["~Exam::X::1 A", "~Exam::X::1 A", "~Broken"], cache, 100.0))
    assert got == {"~Exam::X::1 A": {"new": 35, "due": 4}}
    assert asked[0] == '"deck:~Exam::X::1 A" is:new' and len([q for q in asked if "1 A" in q]) == 2
    asyncio.run(study.deck_counts(FakeCore(), ["~Exam::X::1 A"], cache, 200.0))          # cached: no new asks
    assert len([q for q in asked if "1 A" in q]) == 2
    asyncio.run(study.deck_counts(FakeCore(), ["~Exam::X::1 A"], cache, 500.0))          # stale: asked again
    assert len([q for q in asked if "1 A" in q]) == 4


def test_tiles_carry_the_room_rule_and_next_exams_materials() -> None:
    cy = {"courses": [{"code": "MATH309", "name": "Linear Algebra", "exam": {"sheet": "own"}},
                      {"code": "MEEN221", "name": "Statics", "exam": {"sheet": "none"}}]}
    ahead = [{"id": 29, "course": "MATH309", "title": "Final Exam", "starts_at": "2026-12-08T08:00:00-06:00"}]
    asked: list[tuple[str, int | None, bool]] = []

    def mats(c: str, exam_id: int | None, own: bool) -> dict[str, object]:
        asked.append((c, exam_id, own))
        return {"sheet": None}

    got = study.courses({"courses": {"MEEN221": {"need": "~98"}}}, cy, ahead, preview, mats)
    assert list(got) == ["MATH309", "MEEN221"]
    assert got["MATH309"]["sheet_rule"] == "Your own sheet allowed" and got["MATH309"]["name"] == "Linear Algebra"
    assert got["MEEN221"]["need"] == "~98" and got["MEEN221"]["exam_id"] is None
    assert asked == [("MATH309", 29, True), ("MEEN221", None, False)]


def test_the_real_config_shows_text_where_the_page_expects_text() -> None:
    """An unquoted `: ` in a YAML list item makes a mapping, and the page prints "[object Object]". Every rule and
    bring item must be a string."""
    cfg = study.config(Path(study.__file__).resolve().parents[2] / "config")
    for code, course in (cfg.get("courses") or {}).items():
        for key in ("rules", "bring"):
            bad = [x for x in course.get(key) or [] if not isinstance(x, str)]
            assert not bad, f"{code} {key}: quote these in config/study.yaml: {bad}"
