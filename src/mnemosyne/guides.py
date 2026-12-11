"""Guides (Aman, 2026-11-15): an understanding-shaped document Claude writes for a topic (the mnemosyne-guide skill),
and the deck that comes with it, so reading is followed by recall, section by section, until the end.

- **The document** is filed in Paperless as an AI document: type `Guide`, correspondent `Claude`, tags
  `ai-generated` and `mnemosyne-guide`, the course tags and the semester, plus the subject tags its manifest names.
  Sending it again (an update asked for in a session) files the new copy and replaces the old one the way a lecture
  is replaced: its notes and tags carry over, cards that link to it follow to the new copy at the same page, and the
  old copy goes to Paperless's trash.
- **The deck** is a normal parent `~Guide::<deck>` with one filtered deck per section, `::<n> <name>`, like an exam's
  sections. A section takes the cards Claude chose for it from any course (`notes`, Anki note ids) and the cards
  written for the guide (tagged `src::guide::<slug>::s<n>`, so a held draft joins once it's approved), while they're
  new, due, or below `recall_below`. Studying a section empties it (each card goes home once answered); the next
  build fills it with whatever needs another pass.
- **Who gets a shared card.** A card sits in one filtered deck at a time. A guide outranks the walk and focus decks
  and any exam more than `KEEP_DAYS` away: those decks let go of the guide's cards first, and they are rebuilt after
  it from what's left. An exam closer than that keeps its cards.
- **How long.** A guide's decks live from `active_from` (today unless the manifest names a later day: several guides
  made at once, opened one at a time) until `active_until` (`until`, or `active_days` after that),
  rebuilt at 04:15 after the day's writes and before the exam decks, and on demand. After that they're removed, which
  sends their cards home with their history. This is the fourth kind of filtered deck in CLAUDE.md invariant 9's
  standing exception.
- **An exam set** (Aman, 2026-11-16: the mnemosyne-exam skill's documents, made the guide way) is a guide with
  `exam: "~Exam::<COURSE>-<Exam>"`. It's filed and replaced like any guide, and cards written for it link to it,
  but its sections are the exam's own section decks (budget.yaml `exam_sections`, rebuilt by `exam_decks`), so it
  builds, releases, and lifts no decks of its own. Its new cards join those sections by their lecture tags.
"""

import asyncio
import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, cast

import structlog

from mnemosyne.anki.core_client import Caller, Core, reads
from mnemosyne.ingest.paperless import Doc
from mnemosyne.ledger.db import now
from mnemosyne.schedule import exam_decks
from mnemosyne.schedule.focus import UNCAPPED, build

log = structlog.get_logger()

PREFIX = "~Guide::"
AI_TAG = "ai-generated"           # every document Claude writes (the learner graph skips these too)
GUIDE_TAG = "mnemosyne-guide"
DOC_TYPE = "Guide"                # not Lecture, and never tagged `mnemosyne`: the lecture poller never cards it
AUTHOR = "Claude"
KEEP_DAYS = 7                     # an exam this close keeps its cards from a guide
ACTIVE_DAYS = 21
YIELDING = ("~Walk::", "~Focus::")
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DECK = re.compile(r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$")
NAME = re.compile(r'^[^:"\\]+$')


class GuideError(ValueError):
    pass


def _list(x: object) -> list[Any]:
    return cast(list[Any], x) if isinstance(x, list) else []


@dataclass(frozen=True)
class Section:
    n: int
    name: str                      # the deck's name: short, "Inner products"
    title: str = ""                # the document's heading
    page: int | None = None        # the PDF page it starts on (1-based)
    notes: tuple[int, ...] = ()    # existing Anki notes Claude chose for it, from any course


@dataclass(frozen=True)
class Guide:
    slug: str                      # qm-linalg: the src::guide:: tag and the repo folder docs/guides/<slug>/
    title: str
    deck: str                      # QM-LinAlg → ~Guide::QM-LinAlg
    courses: tuple[str, ...] = ()
    sections: tuple[Section, ...] = ()
    doc_id: int | None = None
    active_until: date | None = None
    recall_below: float = 0.95
    uncap: bool = True             # lift the parent's limits for the day (Aman, 2026-11-15: guides in general)
    paperless_tags: tuple[str, ...] = field(default=(), compare=False)
    exam: str | None = None        # "~Exam::PHYS207-Exam-III": an exam set, whose sections are that exam's decks
    active_from: date | None = None  # its decks wait for this day (staggered guides); the document is filed at once

    @property
    def root(self) -> str:
        return self.exam or f"{PREFIX}{self.deck}"

    @property
    def builds(self) -> bool:
        """Whether its section decks are its own to build (an exam set's belong to `exam_decks`)."""
        return self.exam is None

    def section_deck(self, s: Section) -> str:
        return f"{self.root}::{s.n} {s.name}"

    def tag(self, s: Section) -> str:
        return f"src::guide::{self.slug}::s{s.n}"

    def search(self, s: Section) -> str:
        """The section's cards that want another pass: new, due, or fading below `recall_below`."""
        who = ([f"nid:{','.join(str(n) for n in s.notes)}"] if s.notes else []) + [f"tag:{self.tag(s)}"]
        return f"({' OR '.join(who)}) -is:suspended (is:new OR is:due OR prop:r<{self.recall_below:.2f})"

    def live(self, today: date) -> bool:
        return (self.active_from is None or self.active_from <= today) and (
            self.active_until is None or self.active_until >= today)


def _day(x: object) -> date | None:
    return None if not x else x if isinstance(x, date) else date.fromisoformat(str(x))


def from_manifest(m: dict[str, Any], today: date) -> Guide:
    """docs/guides/<slug>/guide.yaml, as sent to POST /guides. Checked here, since names become deck names."""
    slug, deck = str(m.get("slug", "")), str(m.get("deck", ""))
    if not SLUG.match(slug):
        raise GuideError(f"slug {slug!r}: lowercase words joined by hyphens")
    if not DECK.match(deck):
        raise GuideError(f"deck {deck!r}: letters and digits joined by hyphens")
    raw: list[dict[str, Any]] = m.get("sections") or []
    sections: list[Section] = []
    for i, s in enumerate(raw, 1):
        name = str(s.get("name", "")).strip()
        if not NAME.match(name):
            raise GuideError(f"section {i} name {name!r}: no colons, quotes or backslashes")
        notes = tuple(sorted({int(n) for n in _list(s.get("notes"))}))
        page = s.get("page")
        sections.append(Section(int(s.get("n", i)), name, str(s.get("title", "")), int(page) if page else None, notes))
    if len({s.n for s in sections}) != len(sections):
        raise GuideError("section numbers repeat")
    exam = str(m["exam"]) if m.get("exam") else None
    if exam is not None and not (exam.startswith(exam_decks.PREFIX) and exam.count("::") == 1):
        raise GuideError(f"exam {exam!r}: an exam's parent deck, like ~Exam::PHYS207-Exam-III")
    active_from, until = _day(m.get("active_from")), _day(m.get("until"))
    active_until = until or max(today, active_from or today) + timedelta(days=int(m.get("active_days", ACTIVE_DAYS)))
    if active_from is not None and active_from > active_until:
        raise GuideError(f"active_from {active_from} is after until {active_until}: its decks would never build")
    return Guide(slug, str(m.get("title", slug)), deck, tuple(str(c).upper() for c in _list(m.get("courses"))),
                 tuple(sections), None, active_until, float(m.get("recall_below", 0.95)), bool(m.get("uncap", True)),
                 tuple(str(t) for t in _list(m.get("paperless_tags"))), exam, active_from)


# ---------- the Ledger ----------

def _row(r: sqlite3.Row) -> Guide:
    sections = tuple(Section(int(s["n"]), str(s["name"]), str(s.get("title", "")), s.get("page"),
                             tuple(int(n) for n in _list(s.get("notes")))) for s in _list(json.loads(r["sections"])))
    return Guide(r["slug"], r["title"], r["deck"], tuple(str(c) for c in _list(json.loads(r["courses"]))), sections,
                 int(r["doc_id"]) if r["doc_id"] is not None else None,
                 date.fromisoformat(r["active_until"]) if r["active_until"] else None, float(r["recall_below"]),
                 bool(r["uncap"]), exam=r["exam"], active_from=_day(r["active_from"]))


def load(con: sqlite3.Connection, slug: str) -> Guide | None:
    r = con.execute("SELECT * FROM guide WHERE slug = ?", (slug,)).fetchone()
    return None if r is None else _row(r)


def all_guides(con: sqlite3.Connection) -> list[Guide]:
    return [_row(r) for r in con.execute("SELECT * FROM guide ORDER BY created_at")]


def save(con: sqlite3.Connection, g: Guide) -> None:
    sections = json.dumps([{"n": s.n, "name": s.name, "title": s.title, "page": s.page, "notes": list(s.notes)}
                           for s in g.sections])
    stamp = now()
    con.execute(
        "INSERT INTO guide (slug, title, deck, doc_id, courses, sections, active_until, recall_below, uncap, exam,"
        " active_from, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (slug) DO UPDATE SET"
        " title = excluded.title, deck = excluded.deck, doc_id = excluded.doc_id, courses = excluded.courses,"
        " sections = excluded.sections, active_until = excluded.active_until, recall_below = excluded.recall_below,"
        " uncap = excluded.uncap, exam = excluded.exam, active_from = excluded.active_from, updated_at = excluded.updated_at",
        (g.slug, g.title, g.deck, g.doc_id, json.dumps(list(g.courses)), sections,
         g.active_until.isoformat() if g.active_until else None, g.recall_below, int(g.uncap), g.exam,
         g.active_from.isoformat() if g.active_from else None, stamp, stamp))


def view(g: Guide, link: str | None) -> dict[str, Any]:
    return {"slug": g.slug, "title": g.title, "deck": g.root, "exam": g.exam, "doc_id": g.doc_id, "link": link,
            "courses": list(g.courses), "active_from": g.active_from.isoformat() if g.active_from else None,
            "active_until": g.active_until.isoformat() if g.active_until else None,
            "sections": [{"n": s.n, "name": s.name, "title": s.title, "page": s.page, "deck": g.section_deck(s),
                          "notes": len(s.notes), "tag": g.tag(s)} for s in g.sections]}


# ---------- the decks ----------

def yields(name: str, exam_days: dict[str, date], today: date, walks: bool, keep_days: int = KEEP_DAYS) -> bool:
    """Whether a filtered deck lets a guide take its cards. Walk and focus decks do (only at 04:15, `walks`, when
    the governor rebuilds them right after); an exam deck does when its exam is more than `keep_days` away. A deck
    Aman made himself never does."""
    if name.startswith(YIELDING):
        return walks
    if name.startswith(exam_decks.PREFIX):
        day = exam_days.get("::".join(name.split("::")[:2]))
        return day is None or (day - today).days > keep_days
    return False


def exam_days(con: sqlite3.Connection, tz: str) -> dict[str, date]:
    return {exam_decks.deck_name(str(e["course"]), str(e["title"])): exam_decks.exam_day(str(e["starts_at"]), tz)
            for e in exam_decks.ledger_exams(con)}


async def holders(core: Caller, search: str, decks: dict[int, str]) -> set[str]:
    """The other filtered decks holding cards a section wants."""
    out: set[str] = set()
    offset = 0
    while True:
        page = await core.call("anki_cards_search", {"query": f'({search}) deck:filtered -"deck:{PREFIX}*"',
                                                     "offset": offset, "limit": 100})
        items: list[dict[str, Any]] = page.get("items") or []
        out |= {decks.get(int(c.get("deck_id", 0)), "") for c in items} - {""}
        if not page.get("has_more") or not items:
            return out
        offset += len(items)


# ---------- coverage: does the document teach every card its decks hold? ----------

async def card_ids(core: Caller, query: str) -> list[int]:
    out: list[int] = []
    offset = 0
    while True:
        page = await core.call("anki_cards_search", {"query": query, "offset": offset, "limit": 100})
        items: list[dict[str, Any]] = page.get("items") or []
        out += [int(c["id"]) for c in items]
        if not page.get("has_more") or not items:
            return out
        offset += len(items)


async def existing_notes(core: Core, note_ids: list[int]) -> set[int]:
    """Which of these Anki notes exist (a proposed guide's sections may only name real notes). Read-only."""
    found: set[int] = set()
    async with reads(core) as c:
        for i in range(0, len(note_ids), 100):
            chunk = note_ids[i:i + 100]
            page = await c.call("anki_notes_search", {"query": f"nid:{','.join(map(str, chunk))}", "offset": 0,
                                                      "limit": 100})
            found |= {int(n["id"]) for n in _list(page.get("items"))}
    return found


def status(g: Guide, cov: list[dict[str, Any]], pending: dict[int, int], link: str | None) -> dict[str, Any]:
    """`coverage` summed per section: what each deck can hold, how he holds it, and what still waits for review."""
    out: list[dict[str, Any]] = []
    for i, deck in enumerate(cov):
        cards: list[dict[str, Any]] = deck["cards"]
        seen = [c for c in cards if c["state"] not in ("new", "suspended")]
        n = g.sections[i].n if g.exam is None and i < len(g.sections) else None
        out.append({"deck": deck["deck"], "notes": deck["notes"], "new": sum(c["state"] == "new" for c in cards),
                    "seen": len(seen), "held": sum((c["retrievability"] or 0) >= 0.9 for c in seen),
                    "weak": sum((c["retrievability"] or 1) < 0.8 for c in seen),
                    "waiting_review": pending.get(n, 0) if n is not None else 0})
    return {"slug": g.slug, "title": g.title, "deck": g.root, "doc_id": g.doc_id, "link": link,
            "active_from": g.active_from.isoformat() if g.active_from else None,
            "active_until": g.active_until.isoformat() if g.active_until else None, "sections": out,
            "waiting_review": sum(pending.values())}


def member_queries(con: sqlite3.Connection, g: Guide,
                   sections: dict[str, exam_decks.Sections]) -> list[tuple[str, str]]:
    """Each section deck's whole membership as a search (new, due, or not: everything it can ever hold), in build
    order. A card two match goes to the first, as in Anki. An exam set ends with the exam's `Other` section."""
    if g.exam is None:
        return [(g.section_deck(s), f"({' OR '.join(([f'nid:{",".join(map(str, s.notes))}'] if s.notes else [])
                                                      + [f'tag:{g.tag(s)}'])}) -is:suspended") for s in g.sections]
    row = next((e for e in exam_decks.ledger_exams(con)
                if exam_decks.deck_name(str(e["course"]), str(e["title"])) == g.exam), None)
    spec = sections.get(g.exam)
    if row is None or spec is None:
        raise GuideError(f"{g.exam}: no such exam in the calendar, or no exam_sections for it in budget.yaml")
    raw = row["lectures"]
    lectures = sorted(json.loads(raw) if isinstance(raw, str) else (raw or []))
    tags = " OR ".join(f"tag:course::{str(row['course']).lower()}::l{n:02d}*" for n in lectures)
    own = f"({tags}) -is:suspended"
    skip = f" -nid:{','.join(map(str, spec.untaught))}" if spec.untaught else ""
    out = [(f"{g.exam}::{p.name}", f"(({p.search}){skip} {own})"
            + (f" OR (nid:{','.join(map(str, p.hooks))} -is:suspended)" if p.hooks else "")) for p in spec.parts]
    return [*out, (f"{g.exam}::{len(spec.parts) + 1} {exam_decks.OTHER}", own)]


async def coverage(core: Core, con: sqlite3.Connection, g: Guide,
                   sections: dict[str, exam_decks.Sections]) -> list[dict[str, Any]]:
    """Every card each section's deck can hold, one per note, with what it asks and how he holds it: the list a
    document is checked against (mnemosyne-exam §5e, mnemosyne-guide step 4). Read-only."""
    from mnemosyne.learner import views  # learner imports the review page; keep it lazy

    taken: set[int] = set()
    out: list[dict[str, Any]] = []
    async with reads(core) as c:
        for deck, query in member_queries(con, g, sections):
            fresh = [i for i in await card_ids(c, query) if i not in taken]
            taken |= set(fresh)
            seen_notes: set[int] = set()
            cards: list[dict[str, Any]] = []
            for v in await views(c, fresh):
                if int(v["note_id"]) in seen_notes:
                    continue
                seen_notes.add(int(v["note_id"]))
                cards.append({k: v[k] for k in ("note_id", "prompt", "answer", "state", "retrievability")})
            out.append({"deck": deck, "notes": len(cards), "cards": cards})
    return out


async def sync(con: sqlite3.Connection, core: Core, today: date, tz: str, walks: bool, run: str = "",
               keep_days: int = KEEP_DAYS, release: bool = True) -> dict[str, Any]:
    """Build every live guide's section decks, after the decks that yield let go of its cards (only with `release`:
    budget.yaml `guides.release`); remove the decks of guides that are over. `run` makes the idempotency keys of an
    on-demand build differ from 04:15's. Returns the decks released, so the caller rebuilds them after (exam decks;
    the governor rebuilds walks and focuses)."""
    day = f"{today.isoformat()}{run}"
    guides = [g for g in all_guides(con) if g.live(today) and g.builds]
    ids = await exam_decks.all_decks(core)
    names = {i: n for n, i in ids.items()}
    days = exam_days(con, tz)
    released: dict[str, int] = {}
    for g in guides if release else []:
        for s in g.sections:
            for name in sorted(await holders(core, g.search(s), names)):
                if name in released or not yields(name, days, today, walks, keep_days):
                    continue
                n = await exam_decks.remove_filtered(core, name, f"mn-guide-release-{name}-{day}")
                if n is not None:
                    released[name] = n
    built: dict[str, int] = {}
    for g in guides:
        for s in g.sections:
            name = g.section_deck(s)
            built[name] = await build(core, name, g.search(s), UNCAPPED, "retrievability_ascending",
                                      f"mn-guide-{name}-{day}")
    uncapped: list[str] = []
    ids = await exam_decks.all_decks(core)
    for g in guides:
        if g.uncap and g.root in ids:
            await core.call("anki_deck_limits_update", {
                "deck_id": ids[g.root], "update": {"scope": "today", "values": {
                    "new_cards_per_day": UNCAPPED, "reviews_per_day": UNCAPPED}},
                "idempotency_key": f"mn-guide-uncap-{g.root}-{day}"})
            uncapped.append(g.root)
    wanted = {g.section_deck(s) for g in guides for s in g.sections}
    removed: dict[str, int] = {}
    for name in sorted(n for n in ids if n.startswith(PREFIX) and n.count("::") >= 2 and n not in wanted):
        n = await exam_decks.remove_filtered(core, name, f"mn-guide-remove-{name}-{day}")
        if n is not None:
            removed[name] = n
    out: dict[str, Any] = {"built": built, "released": released, "removed": removed, "uncapped": uncapped}
    log.info("guide_decks_synced", **out)
    return out


# ---------- the document ----------

async def wait_for(task: Any, task_id: str, wait_s: float = 5, tries: int = 60) -> tuple[str, int | None, str]:
    status, new_id, error = "pending", None, ""
    for _ in range(tries):
        status, new_id, error = await task(task_id)
        if status in ("success", "failure"):
            break
        await asyncio.sleep(wait_s)
    return status, new_id, error


def paperless_title(g: Guide) -> str:
    return f"Guide - {g.title}"


async def tag_ids(svc: Any, g: Guide) -> list[int]:
    """The course tags, the semester, the subject tags the manifest names (only ones Paperless has: they're
    Aman's vocabulary, so a missing one is logged, never made up), and the two AI-document tags."""
    from mnemosyne.pipeline import tags as pipeline_tags  # pipeline imports half of mnemosyne; keep it lazy

    t = await pipeline_tags(svc)
    out = [tid for tid, code in t.courses.items() if code in g.courses] + [t.semester]
    for name in g.paperless_tags:
        if (tid := await svc.paperless.tag_id(name)) is not None:
            out.append(tid)
        else:
            log.warning("guide_tag_unknown", guide=g.slug, tag=name)
    for name in (AI_TAG, GUIDE_TAG):
        if (tid := await svc.paperless.tag_id(name, create=True)) is not None:
            out.append(tid)
    return sorted(set(out))


async def file(svc: Any, g: Guide, pdf: bytes) -> dict[str, Any]:
    """File the guide's PDF in Paperless; a new copy replaces the old one (`pipeline.replace_copies`). Returns the
    document id, and what was replaced. The same file sent again changes nothing."""
    from mnemosyne.pipeline import replace_copies
    from mnemosyne.pipeline import tags as pipeline_tags

    p = svc.paperless
    doc_type = await p.document_type_id(DOC_TYPE, create=True)
    author = await p.correspondent_id(AUTHOR, create=True)
    wanted = await tag_ids(svc, g)
    task = await p.upload(pdf, f"{g.slug}.pdf", paperless_title(g), wanted, doc_type, correspondent=author)
    status, new_id, error = await wait_for(p.task, task)
    if status == "failure" and "duplicate" in error.lower():
        m = re.search(r"#(\d+)", error)
        kept = int(m[1]) if m else g.doc_id
        log.info("guide_unchanged", guide=g.slug, document=kept)
        return {"document": kept, "unchanged": True, "replaced": []}
    if status != "success" or new_id is None:
        raise GuideError(f"Paperless didn't take the PDF ({status}): {error[:300]}")
    # Paperless's auto-matching tags a 42-page physics and math text with every course it mentions (MATH-308,
    # PHYS-207, Spring-26 on the first guide), and it can retype it (Exam, for the PHYS 207 exam set, which the poller
    # would take for a returned exam): set exactly ours, before an old copy's tags carry over
    await p.set_tags(new_id, wanted, document_type=doc_type)
    replaced: list[int] = []
    if g.doc_id is not None and g.doc_id != new_id:
        try:
            old: Doc | None = await p.document(g.doc_id)
        except Exception:  # noqa: BLE001 -- the old copy is gone already (trashed by hand): nothing to carry over
            old = None
        if old is not None:
            t = await pipeline_tags(svc)
            await replace_copies(svc, await p.document(new_id), [old], {t.done, t.error})
            replaced.append(old.id)
    log.info("guide_filed", guide=g.slug, document=new_id, replaced=replaced)
    return {"document": new_id, "unchanged": False, "replaced": replaced}
