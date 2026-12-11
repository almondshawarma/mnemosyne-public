"""P4 exam decks: which decks exist on a given day, their searches, and self-removal after the exam."""
import asyncio
import json
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from mnemosyne.anki.core_client import AnkiCoreError, CoreClient
from mnemosyne.schedule import exam_decks as ed

TZ = "America/Chicago"
W = ed.Window(10, 0.85, 0.95)


def exam(course: str, title: str, starts: str, lectures: list[int] | None, confirmed: int = 1,
         kind: str = "exam") -> dict[str, Any]:
    return {"course": course, "title": title, "starts_at": starts, "kind": kind, "confirmed": confirmed,
            "lectures": None if lectures is None else json.dumps(lectures)}


EXAMS = [exam("PHYS207", "Exam I", "2026-09-30T10:20:00-05:00", [2, 3, 4, 5, 6]),
         exam("NUEN201", "Exam I", "2026-10-06T15:55:00-05:00", [1, 2]),
         exam("PHYS207", "Exam II", "2026-10-21T10:20:00-05:00", []),
         exam("MEEN221", "Exam II", "2026-10-30T15:00:00-05:00", None, confirmed=0),
         exam("PHYS207", "Chapter 24 Concept Quiz", "2026-09-27", None, kind="quiz")]


def test_names_match_the_decks_built_by_hand() -> None:
    assert ed.deck_name("PHYS207", "Exam I") == "~Exam::PHYS207-Exam-I"


def test_threshold_ramps_from_start_to_end() -> None:
    assert [ed.threshold(d, W) for d in (10, 9, 5, 1, 0)] == [0.85, 0.86, 0.91, 0.95, 0.95]


def test_exam_day_is_local() -> None:
    assert ed.exam_day("2026-10-01T02:00:00+00:00", TZ) == date(2026, 9, 30), "late evening in Texas"
    assert ed.exam_day("2026-10-02", TZ) == date(2026, 10, 2)


def test_search_takes_new_cards_and_weak_ones() -> None:
    s = ed.search("PHYS207", (2, 3), 0.9)
    assert s == "(tag:course::phys207::l02* OR tag:course::phys207::l03*) -is:suspended (is:new OR prop:r<0.90)"


def test_plan_on_a_given_day() -> None:
    p = ed.plan(EXAMS, date(2026, 9, 26), TZ, W)
    assert [(d.name, d.threshold) for d in p.build] == [("~Exam::PHYS207-Exam-I", 0.92), ("~Exam::NUEN201-Exam-I", 0.85)]
    assert p.passed == [] and p.unmapped == []
    later = ed.plan(EXAMS, date(2026, 10, 12), TZ, W)
    assert later.passed == ["~Exam::PHYS207-Exam-I", "~Exam::NUEN201-Exam-I"]
    assert later.unmapped == ["~Exam::PHYS207-Exam-II"], "confirmed but with no lectures: flagged, not built"
    assert ed.plan(EXAMS, date(2026, 10, 20), TZ, W).unmapped == ["~Exam::PHYS207-Exam-II", "~Exam::MEEN221-Exam-II"]


class DeckCore:
    def __init__(self, decks: set[str]) -> None:
        self.decks = set(decks)
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool, arguments))
        if tool == "anki_decks_list":
            assert 1 <= arguments["limit"] <= 100, "anki-core caps pages at 100"
            names = sorted(self.decks)[arguments["offset"]:arguments["offset"] + 2]
            return {"items": [{"name": n} for n in names], "has_more": arguments["offset"] + 2 < len(self.decks)}
        if tool == "anki_filtered_decks_upsert":
            self.decks.add(arguments["name"])
            return {"state": "committed", "result": {"id": 1, "created": False, "cards": 12}}
        if tool == "anki_filtered_decks_remove":
            self.decks.discard(arguments["name"])
            return {"state": "committed", "result": {"removed": True, "returned_cards": 7}}
        raise AssertionError(tool)

    async def upsert(self, notes: list[dict[str, Any]], idempotency_key: str) -> dict[str, Any]:
        raise NotImplementedError

    async def status(self) -> dict[str, Any]:
        return {}


@pytest.fixture
def con(tmp_path: Any) -> Any:
    from mnemosyne.ledger import db
    c = db.connect(tmp_path / "h.db")
    db.migrate(c)
    for e in EXAMS:
        c.execute("INSERT INTO exam (course, kind, title, starts_at, lectures, confirmed) VALUES (?, ?, ?, ?, ?, ?)",
                  (e["course"], e["kind"], e["title"], e["starts_at"], e["lectures"], e["confirmed"]))
    return c


def test_sync_builds_then_removes_after_the_exam(con: Any) -> None:
    core = DeckCore({"~Exam", "~Exam::PHYS207-Exam-I", "~Walk::Due"})
    out = asyncio.run(ed.sync(con, core, date(2026, 9, 30), TZ, W))
    assert out["built"] == {"~Exam::PHYS207-Exam-I": 12, "~Exam::NUEN201-Exam-I": 12} and out["removed"] == {}
    upsert = next(a for t, a in core.calls if t == "anki_filtered_decks_upsert")
    assert upsert["order"] == "retrievability_ascending" and upsert["reschedule"] is True
    assert "prop:r<0.95" in upsert["search"], "exam day uses the top threshold"

    core.calls.clear()
    out = asyncio.run(ed.sync(con, core, date(2026, 10, 1), TZ, W))
    assert out["removed"] == {"~Exam::PHYS207-Exam-I": 7}, "the day after the exam, its deck goes"
    assert "~Walk::Due" in core.decks and "~Exam" in core.decks, "only past exam decks are removed"
    again = asyncio.run(ed.sync(con, core, date(2026, 10, 1), TZ, W))
    assert again["removed"] == {}, "removal happens once"


FINALS = [exam("PHYS221", "Final Exam", "2026-12-09T08:00:00-06:00", list(range(1, 13))),
          exam("PHYS221", "Exam III", "2026-11-30T10:20:00-06:00", list(range(7, 13))),
          exam("NUEN201", "Final Exam", "2026-12-03", [15, 16, 17])]
WF = ed.Window(10, 0.85, 0.95, finals_days_before=30)


def test_finals_open_on_their_own_window() -> None:
    assert ed.Window.from_budget({"exam_window": {"days_before": 10, "finals_days_before": 30}}) == WF
    assert ed.Window.from_budget({"exam_window": {"days_before": 10}}).days_for("Final Exam") == 10
    assert WF.days_for("Final Exam") == 30 and WF.days_for("Exam III") == 10
    assert WF.days_for("Finalized quiz") == 10, "a whole word only"
    p = ed.plan(FINALS, date(2026, 11, 14), TZ, WF)
    assert [d.name for d in p.build] == ["~Exam::PHYS221-Final-Exam", "~Exam::NUEN201-Final-Exam"], \
        "the midterm, 16 days out, waits for its usual T−10"
    assert {d.name: d.threshold for d in p.build} == {"~Exam::PHYS221-Final-Exam": 0.87,
                                                     "~Exam::NUEN201-Final-Exam": 0.89}, "ramped over 30 days"


def test_a_midterm_gets_its_cards_back_from_the_final() -> None:
    p = ed.plan(FINALS, date(2026, 11, 22), TZ, WF)
    assert ed.later_overlapping(p.build) == ["~Exam::PHYS221-Final-Exam"]
    c = ed.plan(FINALS[2:], date(2026, 11, 22), TZ, WF)
    assert ed.later_overlapping(c.build) == [], "no shared course, nothing to release"


def test_sync_removes_an_over_exam_before_the_final_builds(tmp_path: Any) -> None:
    from mnemosyne.ledger import db
    c = db.connect(tmp_path / "o.db")
    db.migrate(c)
    for e in MID:
        c.execute("INSERT INTO exam (course, kind, title, starts_at, lectures, confirmed) VALUES (?, ?, ?, ?, ?, ?)",
                  (e["course"], e["kind"], e["title"], e["starts_at"], e["lectures"], e["confirmed"]))
    core = DeckCore({"~Exam::PHYS207-Exam-III"})
    asyncio.run(ed.sync(c, core, date(2026, 11, 19), TZ, WF))
    order = [(t, a["name"]) for t, a in core.calls if t != "anki_decks_list"]
    assert order == [("anki_filtered_decks_remove", "~Exam::PHYS207-Exam-III"),
                     ("anki_filtered_decks_upsert", "~Exam::PHYS207-Final-Exam")], "its cards go home first"


def test_sync_empties_the_final_before_the_midterm_builds(tmp_path: Any) -> None:
    from mnemosyne.ledger import db
    c = db.connect(tmp_path / "f.db")
    db.migrate(c)
    for e in FINALS:
        c.execute("INSERT INTO exam (course, kind, title, starts_at, lectures, confirmed) VALUES (?, ?, ?, ?, ?, ?)",
                  (e["course"], e["kind"], e["title"], e["starts_at"], e["lectures"], e["confirmed"]))
    core = DeckCore({"~Exam::PHYS221-Final-Exam"})
    out = asyncio.run(ed.sync(c, core, date(2026, 11, 22), TZ, WF))
    order = [(t, a["name"]) for t, a in core.calls if t != "anki_decks_list"]
    assert order == [("anki_filtered_decks_remove", "~Exam::PHYS221-Final-Exam"),
                     ("anki_filtered_decks_upsert", "~Exam::PHYS221-Exam-III"),
                     ("anki_filtered_decks_upsert", "~Exam::NUEN201-Final-Exam"),
                     ("anki_filtered_decks_upsert", "~Exam::PHYS221-Final-Exam")]
    assert out["released"] == {"~Exam::PHYS221-Final-Exam": 7}


def test_the_client_refuses_tools_off_the_allowlist() -> None:
    client = CoreClient("http://unused.invalid/mcp", "t")
    with pytest.raises(AnkiCoreError, match="allowlist"):
        asyncio.run(client.call("anki_cards_reposition", {"card_ids": [1]}))
    with pytest.raises(AnkiCoreError, match="today-only"):
        asyncio.run(client.call("anki_deck_limits_update", {"deck_id": 1, "update": {"scope": "this_deck"}}))


# Sections (Aman, 2026-11-13): an exam's deck split into filtered subdecks under a normal parent.
SEC = ed.Sections((ed.Section("1 Charges", "tag:a"), ed.Section("2 Induction", "tag:b")), uncap=True)
MID = [exam("PHYS207", "Exam III", "2026-11-18T10:20:00-06:00", [10, 11, 12, 13]),
       exam("PHYS207", "Final Exam", "2026-12-09T10:00:00-06:00", list(range(2, 15)))]


def test_sections_come_from_the_budget() -> None:
    raw = {"exam_sections": {"~Exam::PHYS207-Exam-III": {"uncap": True, "parts": [
        {"name": "1 Charges", "search": "tag:a"}, {"name": "2 Induction", "search": "tag:b"}]}}}
    assert ed.Sections.from_budget(raw) == {"~Exam::PHYS207-Exam-III": SEC}
    assert ed.Sections.from_budget({}) == {}


def test_plan_splits_a_sectioned_exam() -> None:
    p = ed.plan(MID, date(2026, 11, 14), TZ, WF, {"~Exam::PHYS207-Exam-III": SEC})
    names = [d.name for d in p.build]
    assert names[:3] == ["~Exam::PHYS207-Exam-III::1 Charges", "~Exam::PHYS207-Exam-III::2 Induction",
                         "~Exam::PHYS207-Exam-III::3 Other"], "the named sections in order, then the rest"
    assert "~Exam::PHYS207-Exam-III" not in names, "the exam's own deck is the parent, never built"
    assert p.build[0].search.startswith("(tag:a) (tag:course::phys207::l10*")
    assert p.parents == {"~Exam::PHYS207-Exam-III": True}
    assert ed.later_overlapping(p.build) == ["~Exam::PHYS207-Final-Exam"], "sections of one exam aren't 'later'"
    after = ed.plan(MID, date(2026, 11, 19), TZ, WF, {"~Exam::PHYS207-Exam-III": SEC})
    assert after.passed == ["~Exam::PHYS207-Exam-III::1 Charges", "~Exam::PHYS207-Exam-III::2 Induction",
                            "~Exam::PHYS207-Exam-III::3 Other"], "after the exam only the sections are removed"


def test_a_section_takes_its_hooks_from_any_course_while_they_need_a_pass() -> None:
    raw = {"exam_sections": {"~Exam::PHYS207-Exam-III": {"parts": [
        {"name": "1 Charges", "search": "tag:a", "hooks": [7, 5, 7]}, {"name": "2 Induction", "search": "tag:b"}]}}}
    sec = ed.Sections.from_budget(raw)["~Exam::PHYS207-Exam-III"]
    assert sec.parts[0].hooks == (5, 7)
    p = ed.plan(MID, date(2026, 11, 14), TZ, WF, {"~Exam::PHYS207-Exam-III": sec})
    first, second = p.build[0], p.build[1]
    assert first.search.startswith("(((tag:a) (tag:course::phys207::l10*")
    assert first.search.endswith(f" OR (nid:5,7 -is:suspended (is:new OR prop:r<{first.threshold:.2f})))"), \
        "hooks skip the lecture restriction but keep the recall threshold"
    assert "nid:" not in second.search


def test_untaught_cards_skip_the_sections_and_wait_in_other() -> None:
    raw = {"exam_sections": {"~Exam::PHYS207-Exam-III": {"untaught": [9, 8], "parts": [
        {"name": "1 Charges", "search": "tag:a"}, {"name": "2 Induction", "search": "tag:b"}]}}}
    sec = ed.Sections.from_budget(raw)["~Exam::PHYS207-Exam-III"]
    p = ed.plan(MID, date(2026, 11, 14), TZ, WF, {"~Exam::PHYS207-Exam-III": sec})
    one, two, other = p.build[:3]
    assert one.search.startswith("(tag:a) -nid:8,9 (") and two.search.startswith("(tag:b) -nid:8,9 (")
    assert other.name.endswith("3 Other") and "-nid" not in other.search, "never left out: they're learned last"


def test_a_timed_exam_is_over_hours_after_it_starts() -> None:
    sec = {"~Exam::PHYS207-Exam-III": SEC}
    ct = ZoneInfo(TZ)
    during = ed.plan(MID, date(2026, 11, 18), TZ, WF, sec, datetime(2026, 11, 18, 12, 0, tzinfo=ct))
    assert during.passed == [] and during.build[0].name.startswith("~Exam::PHYS207-Exam-III::"), "still in the room"
    after = ed.plan(MID, date(2026, 11, 18), TZ, WF, sec, datetime(2026, 11, 18, 14, 30, tzinfo=ct))
    assert after.passed == ed.section_names("~Exam::PHYS207-Exam-III", SEC), "four hours on, its decks come down"
    assert [d.name for d in after.build] == ["~Exam::PHYS207-Final-Exam"], "the final takes its cards today"
    assert ed.plan(MID, date(2026, 11, 18), TZ, WF, sec).passed == [], "no clock: the old rule, the next day"
    quiz = [exam("PHYS207", "Exam IV", "2026-11-18", [10])]
    late = datetime(2026, 11, 18, 23, 0, tzinfo=ct)
    assert ed.plan(quiz, date(2026, 11, 18), TZ, WF, None, late).passed == [], "a bare date lasts the whole day"
    assert ed.Window.from_budget({"exam_window": {"over_after_hours": 3}}).over_after_hours == 3.0


class SectionCore(DeckCore):
    """Knows which decks are normal (anki-core refuses to remove those) and how many cards a search matches."""
    def __init__(self, decks: set[str], normal: set[str], empty: set[str] = frozenset()) -> None:  # type: ignore[assignment]
        super().__init__(decks | normal)
        self.normal = set(normal)
        self.empty = set(empty)

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool == "anki_filtered_decks_remove" and arguments["name"] in self.normal:
            self.calls.append((tool, arguments))
            raise AnkiCoreError(f"anki_filtered_decks_remove: INVALID_ARGUMENT deck {arguments['name']} exists "
                                "and is not a filtered deck")
        if tool == "anki_cards_search":
            self.calls.append((tool, arguments))
            return {"total": 0 if any(s in arguments["query"] for s in self.empty) else 5}
        if tool == "anki_deck_limits_update":
            self.calls.append((tool, arguments))
            return {"state": "committed"}
        if tool == "anki_filtered_decks_upsert" and "::" in arguments["name"].removeprefix("~Exam::"):
            parent = arguments["name"].rsplit("::", 1)[0]
            self.decks.add(parent)
            self.normal.add(parent)
        return await super().call(tool, arguments)


def mid_con(tmp_path: Any) -> Any:
    from mnemosyne.ledger import db
    c = db.connect(tmp_path / "m.db")
    db.migrate(c)
    for e in MID:
        c.execute("INSERT INTO exam (course, kind, title, starts_at, lectures, confirmed) VALUES (?, ?, ?, ?, ?, ?)",
                  (e["course"], e["kind"], e["title"], e["starts_at"], e["lectures"], e["confirmed"]))
    return c


def test_sync_replaces_the_single_deck_with_sections(tmp_path: Any) -> None:
    c = mid_con(tmp_path)
    core = SectionCore({"~Exam::PHYS207-Exam-III", "~Exam::PHYS207-Final-Exam"}, set(), empty={"tag:b"})
    out = asyncio.run(ed.sync(c, core, date(2026, 11, 14), TZ, WF, {"~Exam::PHYS207-Exam-III": SEC}))
    writes = [(t, a.get("name", a.get("deck_id"))) for t, a in core.calls
              if t not in ("anki_decks_list", "anki_cards_search")]
    assert writes[:2] == [("anki_filtered_decks_remove", "~Exam::PHYS207-Final-Exam"),
                          ("anki_filtered_decks_remove", "~Exam::PHYS207-Exam-III")], \
        "the final lets go, then the old single deck goes so sections can live under its name"
    assert ("anki_filtered_decks_upsert", "~Exam::PHYS207-Exam-III::1 Charges") in writes
    assert ("anki_filtered_decks_upsert", "~Exam::PHYS207-Exam-III::2 Induction") not in writes, \
        "nothing left to take: removed, not built (Anki refuses an empty filtered deck)"
    assert out["built"]["~Exam::PHYS207-Exam-III::2 Induction"] == 0
    assert out["uncapped"] == ["~Exam::PHYS207-Exam-III"]
    limits = next(a for t, a in core.calls if t == "anki_deck_limits_update")
    assert limits["update"]["scope"] == "today"

    core.calls.clear()   # next day: the parent is normal now, and is never handed to the remove tool again
    asyncio.run(ed.sync(c, core, date(2026, 11, 15), TZ, WF, {"~Exam::PHYS207-Exam-III": SEC}))
    assert ("anki_filtered_decks_remove", "~Exam::PHYS207-Exam-III") not in [
        (t, a.get("name")) for t, a in core.calls]

    core.calls.clear()   # after the exam: sections go, the parent stays (it holds no cards of its own)
    out = asyncio.run(ed.sync(c, core, date(2026, 11, 19), TZ, WF, {"~Exam::PHYS207-Exam-III": SEC}))
    assert "~Exam::PHYS207-Exam-III::1 Charges" in out["removed"] and "~Exam::PHYS207-Exam-III" not in out["removed"]


def test_a_normal_parent_left_after_unsectioning_doesnt_break_the_run(tmp_path: Any) -> None:
    c = mid_con(tmp_path)
    core = SectionCore(set(), {"~Exam::PHYS207-Exam-III"})
    out = asyncio.run(ed.sync(c, core, date(2026, 11, 19), TZ, WF))
    assert out["removed"] == {}, "a past exam's normal parent is skipped, not an error"


def test_no_uncap_unless_asked(tmp_path: Any) -> None:
    c = mid_con(tmp_path)
    core = SectionCore(set(), set())
    capped = ed.Sections(SEC.parts, uncap=False)
    out = asyncio.run(ed.sync(c, core, date(2026, 11, 14), TZ, WF, {"~Exam::PHYS207-Exam-III": capped}))
    assert out["uncapped"] == [] and not any(t == "anki_deck_limits_update" for t, _ in core.calls)
