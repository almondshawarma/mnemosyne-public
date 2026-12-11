"""Exam decks (PLAN §5.2): one filtered deck per mapped exam, from T−10 until the exam is over (a timed exam
`over_after_hours` after it starts, a bare date at the end of its day), then removed at the next build.
Finals open earlier when budget.yaml sets `finals_days_before` (Aman, 2026-11-13: grind every final from mid-November).

`plan` is pure: it turns the Ledger's exams and today's date into the decks that should exist. `sync` applies
that plan through anki-core at 04:15 (invariant 8), exam decks before walk decks, since a card sits in at most
one filtered deck. Removing a filtered deck returns its cards home with their history, so nothing is lost.
"""

import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

import structlog

from mnemosyne.anki.core_client import AnkiCoreError, Caller, Core

log = structlog.get_logger()
PREFIX = "~Exam::"


@dataclass(frozen=True)
class Window:
    days_before: int = 10
    r_start: float = 0.85
    r_end: float = 0.95
    finals_days_before: int | None = None   # a final's own window; None: the same as every exam's
    # A timed exam is over this long after it starts (Aman, 2026-11-18: Exam III's decks held the final's cards all
    # afternoon): its decks come down at the next build instead of the next day's 04:15.
    over_after_hours: float = 4.0

    @classmethod
    def from_budget(cls, budget: dict[str, Any]) -> "Window":
        w: dict[str, Any] = budget.get("exam_window") or {}
        finals = w.get("finals_days_before")
        return cls(int(w.get("days_before", 10)), float(w.get("r_threshold_start", 0.85)),
                   float(w.get("r_threshold_end", 0.95)), None if finals is None else int(finals),
                   float(w.get("over_after_hours", 4.0)))

    def days_for(self, title: str) -> int:
        """How many days before this exam its deck opens."""
        if self.finals_days_before is not None and re.search(r"\bfinal\b", title, re.IGNORECASE):
            return self.finals_days_before
        return self.days_before


@dataclass(frozen=True)
class Section:
    """One part of an exam, studied on its own (Aman, 2026-11-13): `~Exam::<exam>::<name>`, a filtered deck under
    the exam's deck, which then becomes a normal parent (Anki refuses children under a filtered deck). Studying
    the parent is the general session; each child is a targeted one."""
    name: str        # "1 Charges in B": the number sets Anki's order
    search: str      # which of the exam's cards belong here; a card two sections match goes to the first
    # Cards from outside the exam's lectures that this section's reading leans on (Aman, 2026-11-16: "make the best
    # pedagogical choice"): a weak foundation, recalled right after the reading that uses it. Same θ rule as the rest.
    hooks: tuple[int, ...] = ()


@dataclass(frozen=True)
class Sections:
    parts: tuple[Section, ...]
    uncap: bool = False   # lift the parent's limits for the day (its preset would cap a general session)
    # Exam cards the guide doesn't teach (Aman, 2026-11-16: never left out, "at least I'll learn them"): they skip
    # every named section and land in the last one, Other, so they come after what he has read.
    untaught: tuple[int, ...] = ()

    @classmethod
    def from_budget(cls, budget: dict[str, Any]) -> dict[str, "Sections"]:
        raw: dict[str, Any] = budget.get("exam_sections") or {}
        out: dict[str, Sections] = {}
        for deck, spec in raw.items():
            parts: list[dict[str, Any]] = spec.get("parts") or []
            out[str(deck)] = cls(tuple(Section(str(p["name"]), str(p["search"]),
                                               tuple(sorted({int(n) for n in cast(list[Any], p.get("hooks") or [])})))
                                       for p in parts),
                                 bool(spec.get("uncap", False)),
                                 tuple(sorted({int(n) for n in cast(list[Any], spec.get("untaught") or [])})))
        return out


OTHER = "Other"       # the last section: whatever the named ones don't match, built only when something does
UNCAPPED = 9999


@dataclass(frozen=True)
class ExamDeck:
    name: str
    course: str
    title: str
    day: date
    lectures: tuple[int, ...]
    threshold: float
    search: str
    parent: str | None = None    # set for a section: the exam's deck, a normal deck holding the sections


@dataclass
class Plan:
    build: list[ExamDeck] = field(default_factory=list[ExamDeck])
    passed: list[str] = field(default_factory=list[str])       # deck names whose exam is over
    unmapped: list[str] = field(default_factory=list[str])     # exams in the window with no lectures yet
    parents: dict[str, bool] = field(default_factory=dict[str, bool])  # sectioned exams' decks → uncap


def sectioned(d: ExamDeck, s: Sections) -> list[ExamDeck]:
    """The exam's deck split into its sections, in order, then the rest."""
    parts = [*s.parts, Section(f"{len(s.parts) + 1} {OTHER}", "deck:*")]
    return [ExamDeck(f"{d.name}::{p.name}", d.course, d.title, d.day, d.lectures, d.threshold,
                     section_search(p, d.search, d.threshold, () if p is parts[-1] else s.untaught),
                     parent=d.name) for p in parts]


def section_search(p: Section, exam_search: str, theta: float, untaught: tuple[int, ...] = ()) -> str:
    """The exam's cards this section matches (less the ones the guide doesn't teach, which wait for Other), plus
    its hooks (any course) while they're new or below θ."""
    skip = f" -nid:{','.join(map(str, untaught))}" if untaught else ""
    own = f"({p.search}){skip} {exam_search}"
    if not p.hooks:
        return own
    return f"(({own}) OR (nid:{','.join(map(str, p.hooks))} -is:suspended (is:new OR prop:r<{theta:.2f})))"


def section_names(name: str, s: Sections) -> list[str]:
    return [f"{name}::{p.name}" for p in s.parts] + [f"{name}::{len(s.parts) + 1} {OTHER}"]


def deck_name(course: str, title: str) -> str:
    """The name Aman used on Desktop: ~Exam::PHYS207-Exam-I."""
    return f"{PREFIX}{course}-{re.sub(r'\s+', '-', title.strip())}"


def exam_day(starts_at: str, tz: str) -> date:
    """A bare date is a calendar day in Texas; a timestamp is converted to local time first."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", starts_at):
        return date.fromisoformat(starts_at)
    moment = datetime.fromisoformat(starts_at)
    return (moment if moment.tzinfo is None else moment.astimezone(ZoneInfo(tz))).date()


def is_over(starts_at: str, now: datetime | None, w: Window) -> bool:
    """A timed exam is over `over_after_hours` after it starts; a bare date (or no clock) waits for the next day."""
    if now is None or re.fullmatch(r"\d{4}-\d{2}-\d{2}", starts_at):
        return False
    start = datetime.fromisoformat(starts_at)
    if start.tzinfo is None or now.tzinfo is None:
        return False
    return now >= start + timedelta(hours=w.over_after_hours)


def threshold(days_left: int, w: Window, days_before: int | None = None) -> float:
    """Recall threshold θ: r_start when the deck opens (T−days_before), rising linearly to r_end at T−1 (and on
    exam day)."""
    opens = w.days_before if days_before is None else days_before
    span = max(opens - 1, 1)
    done = min(max(opens - days_left, 0), span)
    return round(w.r_start + (w.r_end - w.r_start) * done / span, 2)


def search(course: str, lectures: tuple[int, ...], theta: float) -> str:
    """Unseen cards come in so they get seen; seen ones only while their recall is below θ."""
    tags = " OR ".join(f"tag:course::{course.lower()}::l{n:02d}*" for n in lectures)
    return f"({tags}) -is:suspended (is:new OR prop:r<{theta:.2f})"


def plan(exams: list[dict[str, Any]], today: date, tz: str, w: Window,
         sections: dict[str, Sections] | None = None, now: datetime | None = None) -> Plan:
    out = Plan()
    split = sections or {}
    for e in exams:
        if e.get("kind") != "exam":
            continue
        day = exam_day(str(e["starts_at"]), tz)
        name = deck_name(str(e["course"]), str(e["title"]))
        days_left = (day - today).days
        if days_left < 0 or is_over(str(e["starts_at"]), now, w):
            # A sectioned exam's own deck is a normal parent: only its sections are filtered decks to remove
            out.passed.extend(section_names(name, split[name]) if name in split else [name])
            continue
        opens = w.days_for(str(e["title"]))
        if days_left > opens:
            continue
        raw = e.get("lectures")
        lectures = tuple(sorted(json.loads(raw) if isinstance(raw, str) else (raw or [])))
        if not e.get("confirmed") or not lectures:
            out.unmapped.append(name)
            continue
        theta = threshold(days_left, w, opens)
        whole = ExamDeck(name, str(e["course"]), str(e["title"]), day, lectures, theta,
                         search(str(e["course"]), lectures, theta))
        if name in split:
            out.build.extend(sectioned(whole, split[name]))
            out.parents[name] = split[name].uncap
        else:
            out.build.append(whole)
    return out


def later_overlapping(build: list[ExamDeck]) -> list[str]:
    """Decks that share a course with a nearer exam's deck. A rebuild only takes cards that aren't already in a
    filtered deck, so a final holding a midterm's lectures would starve the midterm's deck; these are emptied
    first, then rebuilt after it, nearest exam first. One exam's sections share its day and aren't 'later'."""
    first: dict[str, date] = {}
    later: list[str] = []
    for d in sorted(build, key=lambda d: d.day):
        if d.course in first and d.day > first[d.course]:
            later.append(d.name)
        first.setdefault(d.course, d.day)
    return later


def ledger_exams(con: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(r) for r in con.execute("SELECT * FROM exam ORDER BY starts_at")]


async def all_decks(core: Caller) -> dict[str, int]:
    """Every deck by name, with its id."""
    decks: dict[str, int] = {}
    offset = 0
    while True:
        page = await core.call("anki_decks_list", {"offset": offset, "limit": 100})  # anki-core caps pages at 100
        items: list[dict[str, Any]] = page.get("items") or []
        decks |= {str(d["name"]): int(d.get("id", 0)) for d in items}
        if not page.get("has_more") or not items:
            return decks
        offset += len(items)


async def existing_exam_decks(core: Caller) -> set[str]:
    return {name for name in await all_decks(core) if name.startswith(PREFIX)}


def returned(receipt: dict[str, Any]) -> int:
    return int((receipt.get("result") or receipt).get("returned_cards", 0))


async def remove_filtered(core: Core, name: str, key: str) -> int | None:
    """Remove a filtered deck; None when the name is a normal deck (a sectioned exam's parent), which anki-core
    refuses to touch and which holds no cards of its own."""
    try:
        return returned(await core.call("anki_filtered_decks_remove", {"name": name, "idempotency_key": key}))
    except AnkiCoreError as exc:
        if "not a filtered deck" not in str(exc):
            raise
        return None


async def build_section(core: Core, d: ExamDeck, key: str) -> int:
    """A section with nothing left to take is removed instead: Anki refuses to build an empty filtered deck."""
    matching = await core.call("anki_cards_search", {
        "query": f'({d.search}) (-deck:filtered OR "deck:{d.name}")', "offset": 0, "limit": 1})
    if int(matching.get("total", 0)) == 0:
        await remove_filtered(core, d.name, f"{key}-empty")
        return 0
    receipt = await core.call("anki_filtered_decks_upsert", {
        "name": d.name, "search": d.search, "limit": UNCAPPED, "order": "retrievability_ascending",
        "reschedule": True, "idempotency_key": key})
    return int((receipt.get("result") or receipt).get("cards", 0))


async def sync(con: sqlite3.Connection, core: Core, today: date, tz: str, w: Window,
               sections: dict[str, Sections] | None = None, run: str = "", now: datetime | None = None
               ) -> dict[str, Any]:
    """Build or refresh every exam deck in its window; remove the decks of exams that are over. An exam listed in
    budget.yaml's `exam_sections` is built as sections under its deck instead (`Sections`). `run` makes a second
    build the same day (after a guide took some cards) differ from the first in its idempotency keys."""
    day = f"{today.isoformat()}{run}"
    p = plan(ledger_exams(con), today, tz, w, sections, now)
    # Over exams first, so their cards are home before the later exams' decks are built (2026-11-18: removed last,
    # a finished exam kept the final's sections empty until the following day's build).
    removed: dict[str, int] = {}
    for name in sorted(set(p.passed) & await existing_exam_decks(core)):
        n = await remove_filtered(core, name, f"mn-exam-remove-{name}-{day}")
        if n is not None:
            removed[name] = n
    released: dict[str, int] = {}
    for name in sorted(set(later_overlapping(p.build)) & await existing_exam_decks(core)):
        n = await remove_filtered(core, name, f"mn-exam-release-{name}-{day}")
        if n is not None:
            released[name] = n
    existing = await existing_exam_decks(core)
    for parent in sorted(p.parents):
        # Still the old single filtered deck? It must go before sections can live under its name.
        if parent in existing and not any(n.startswith(f"{parent}::") for n in existing):
            n = await remove_filtered(core, parent, f"mn-exam-unsplit-{parent}-{day}")
            if n is not None:
                released[parent] = n
    built: dict[str, int] = {}
    for d in sorted(p.build, key=lambda d: d.day):   # nearest exam first: it gets the shared cards
        if d.parent is not None:
            built[d.name] = await build_section(core, d, f"mn-exam-{d.name}-{day}")
            continue
        receipt = await core.call("anki_filtered_decks_upsert", {
            "name": d.name, "search": d.search, "limit": UNCAPPED, "order": "retrievability_ascending",
            "reschedule": True, "idempotency_key": f"mn-exam-{d.name}-{day}"})
        built[d.name] = int((receipt.get("result") or receipt).get("cards", 0))
    uncapped: list[str] = []
    if any(p.parents.values()):
        ids = await all_decks(core)
        for parent in sorted(n for n, up in p.parents.items() if up and n in ids):
            # Today only (resets at rollover): the parent's preset would cap the general session at its new/day
            await core.call("anki_deck_limits_update", {
                "deck_id": ids[parent], "update": {"scope": "today", "values": {
                    "new_cards_per_day": UNCAPPED, "reviews_per_day": UNCAPPED}},
                "idempotency_key": f"mn-exam-uncap-{parent}-{day}"})
            uncapped.append(parent)
    out: dict[str, Any] = {"built": built, "removed": removed, "released": released, "unmapped": p.unmapped,
                           "uncapped": uncapped, "thresholds": {d.name: d.threshold for d in p.build}}
    log.info("exam_decks_synced", **out)
    return out
