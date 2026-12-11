"""The study zone (/study, Aman 2026-12-02): his study blocks from the shared Helios calendar, the exams they lead
to, each course's materials (study sets, cram sheets, formula sheets, practice exams), focus timers, and a log of
what he actually did.

Read-only over the Ledger's calendar sync (`calendar_event`, written by Helios every 30 min), the `exam` table, the
study materials index (materials.py: every sheet, set, practice exam, and key in Paperless, with its role and exam),
`config/courses.yaml` (what each exam allows in the room) and `config/study.yaml` (this season's targets, rooms,
habits). Its one write is `study_log`, which Claude reads to reshuffle a plan that slipped. Every file opens from
Paperless (its preview: the PDF itself, newest version), so editing a sheet in place updates the page too.
"""
from __future__ import annotations

import asyncio
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import yaml

from mnemosyne.ledger.db import now

CALENDAR = "Helios"
COURSE = re.compile(r"\b([A-Z]{4})\s?(\d{3})\b")
FOOTER = re.compile(r"\s*\(Claude study block[^)]*\)\s*$")
# "· Drill A: http://…/documents/655/preview/#page=9": the name a block's description gives a link
NAMED_LINK = re.compile(r"^[\s·•*-]*(?P<name>[^\n]*?\S)\s*:\s+(?:https?://\S*?)?/documents/(?P<doc>\d+)/"
                        r"(?:details|preview)?/?(?:#page=(?P<page>\d+))?", re.MULTILINE)
# "Cards (after the reading):" then "· ~Exam::MATH309-Final-Exam::1 Separation of variables — new ones too" lines:
# the Anki decks a block ends in (a section deck, or an exam's whole deck)
CARDS_HEAD = re.compile(r"^\s*Cards\b(?P<when>[^:\n]*):\s*$")
DECK_LINE = re.compile(r"^[\s·•*-]*(?P<deck>~[^\n—]*?[^\s—])\s*(?:—\s*(?P<note>.*?))?\s*$")
OPEN_HEAD = re.compile(r"^\s*Open:\s*$")
KINDS = ("session", "skip", "miss", "note")
SHEET_RULES = {"own": "Your own sheet allowed", "provided": "Formula sheet provided", "none": "No formula sheet"}


def course_of(title: str) -> str | None:
    """'PHYS 207 · Final Push' → 'PHYS207'; None for a block that names no course."""
    m = COURSE.search(title or "")
    return f"{m[1]}{m[2]}" if m else None


def minutes(start: str, end: str) -> int:
    try:
        return max(0, round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() / 60))
    except ValueError:
        return 0


def blocks(con: sqlite3.Connection, since: str, until: str) -> list[dict[str, Any]]:
    """The Helios calendar's events in [since, until), once each: the sync stores a shared event once per account,
    all with the same event id (the source_id's last part)."""
    rows = con.execute(
        "SELECT source_id, title, start, end, description, all_day, status FROM calendar_event"
        " WHERE calendar = ? AND start >= ? AND start < ? ORDER BY start", (CALENDAR, since, until)).fetchall()
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for r in rows:
        if str(r["status"] or "") == "cancelled" or str(r["all_day"] or "0") in ("1", "True", "true"):
            continue
        eid = str(r["source_id"]).rsplit(":", 1)[-1]
        if eid in seen:
            continue
        seen.add(eid)
        title, start, end = str(r["title"] or ""), str(r["start"]), str(r["end"] or r["start"])
        description = FOOTER.sub("", str(r["description"] or "")).strip()
        out.append({"id": eid, "title": title, "course": course_of(title), "start": start, "end": end,
                    "minutes": minutes(start, end), "description": description, "note": plain(description),
                    "cards": block_cards(description)})
    return out


def exams(con: sqlite3.Connection, since: str) -> list[dict[str, Any]]:
    cols = {r[1] for r in con.execute("PRAGMA table_info(exam)")}
    kind = " AND kind = 'exam'" if "kind" in cols else ""
    rows = con.execute(f"SELECT id, course, title, starts_at FROM exam WHERE starts_at >= ?{kind} ORDER BY starts_at",
                       (since,)).fetchall()
    return [dict(r) for r in rows]


def config(config_dir: Path) -> dict[str, Any]:
    path = config_dir / "study.yaml"
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}


def doc_link(preview: Any, item: dict[str, Any]) -> dict[str, Any]:
    """A config link: {label, url} as is, or {label, doc[, page]} → that Paperless document's PDF (at the page)."""
    if item.get("doc") is not None:
        url = str(preview(int(item["doc"]))) + (f"#page={item['page']}" if item.get("page") else "")
        return {"label": item.get("label", f"doc {item['doc']}"), "url": url, "note": item.get("note", "")}
    return {"label": item.get("label", item.get("url", "")), "url": item.get("url", ""), "note": item.get("note", "")}


def block_docs(description: str, linked: list[tuple[int, int | None]], labels: dict[int, str],
               preview: Any) -> list[dict[str, Any]]:
    """The Paperless documents a block's description links to, as buttons opening at the page the link names: the
    name its line gives it ("· Drill A: <link>"), else its label from the materials index (or 'Document N'); `of`
    is the material it opens."""
    names = {(int(m["doc"]), int(m["page"]) if m["page"] else None): m["name"] for m in NAMED_LINK.finditer(description)}
    out: list[dict[str, Any]] = []
    for doc, page in dict.fromkeys(linked):
        of = labels.get(doc, f"Document {doc}") + (f", p. {page}" if page else "")
        out.append({"doc": doc, "page": page, "label": names.get((doc, page)) or of, "of": of,
                    "url": str(preview(doc)) + (f"#page={page}" if page else "")})
    return out


def deck_label(deck: str) -> str:
    """'~Exam::MATH309-Final-Exam::1 Separation of variables' → '1 Separation of variables'; an exam's own deck →
    'Whole deck'."""
    parts = deck.split("::")
    return parts[-1] if len(parts) > 2 else "Whole deck"


def block_cards(description: str) -> dict[str, Any]:
    """The Anki decks a block's description names under its 'Cards …:' line, in order: {when, decks: [{deck, label,
    note}]}. `when` is the heading's own words ('after the reading'); a block with no such line has no decks."""
    lines = description.splitlines()
    for n, line in enumerate(lines):
        if (head := CARDS_HEAD.match(line)) is None:
            continue
        decks: list[dict[str, Any]] = []
        for nxt in lines[n + 1:]:
            if (m := DECK_LINE.match(nxt)) is None:
                break
            deck = m["deck"].strip()
            decks.append({"deck": deck, "label": deck_label(deck), "note": (m["note"] or "").strip()})
        return {"when": head["when"].strip(" ()"), "decks": decks}
    return {"when": "", "decks": []}


def soon_decks(blocks_: list[dict[str, Any]], clock: datetime, ahead_hours: float = 36) -> list[str]:
    """The decks named by blocks that haven't ended an hour ago and start within `ahead_hours`: the ones worth a
    live count (a time without an offset is taken as UTC)."""
    def at(s: str) -> datetime:
        t = datetime.fromisoformat(s)
        return t if t.tzinfo else t.replace(tzinfo=UTC)
    return list(dict.fromkeys(
        d["deck"] for b in blocks_ for d in b["cards"]["decks"]
        if at(b["end"]) > clock - timedelta(hours=1) and at(b["start"]) < clock + timedelta(hours=ahead_hours)))


async def deck_counts(core: Any, decks: list[str], cache: dict[str, tuple[float, dict[str, int]]], clock: float,
                      ttl: float = 300) -> dict[str, dict[str, int]]:
    """What each deck holds for him right now, from anki-core's card search: {new, due} (due: reviews and learning
    cards due today), a deck's subdecks included. Read-only; each deck is cached `ttl` seconds, and a deck anki-core
    can't count is left out."""
    gate = asyncio.Semaphore(4)

    async def one(deck: str) -> tuple[str, dict[str, int] | None]:
        hit = cache.get(deck)
        if hit is not None and clock - hit[0] < ttl:
            return deck, hit[1]
        query = '"deck:' + deck.replace('"', "") + '"'
        async with gate:
            try:
                new = await core.call("anki_cards_search", {"query": f"{query} is:new", "limit": 1})
                due = await core.call("anki_cards_search", {"query": f"{query} (is:due OR is:learn)", "limit": 1})
            except Exception:  # noqa: BLE001 - a count is a nicety; the page still works without it
                return deck, None
        got = {"new": int(new.get("total") or 0), "due": int(due.get("total") or 0)}
        cache[deck] = (clock, got)
        return deck, got

    return {d: c for d, c in await asyncio.gather(*(one(d) for d in dict.fromkeys(decks))) if c is not None}


def plain(description: str) -> str:
    """The description without its 'Open:' and 'Cards …:' lists (the page shows those as buttons)."""
    keep: list[str] = []
    skipping = False
    for line in description.splitlines():
        if OPEN_HEAD.match(line) or CARDS_HEAD.match(line):
            skipping = True
            continue
        if skipping and (not line.strip() or line.lstrip().startswith(("·", "•", "- ", "* ", "~"))):
            continue
        skipping = False
        keep.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip()


def courses(cfg: dict[str, Any], courses_yaml: dict[str, Any], exams_ahead: list[dict[str, Any]], preview: Any,
            materials_for: Any) -> dict[str, dict[str, Any]]:
    """Each course's tile: config/study.yaml's entry (links resolved), what the room allows (courses.yaml), and its
    materials for its next exam (`materials_for(course, exam_id, own)`: materials.for_course). Courses with an exam
    ahead come first, in exam order; a course with neither an exam ahead nor a study.yaml entry has no tile."""
    raw = cast(dict[str, dict[str, Any]], cfg.get("courses") or {})
    rules = {str(c["code"]): cast(dict[str, Any], c.get("exam") or {})
             for c in cast(list[dict[str, Any]], courses_yaml.get("courses") or [])}
    names = {str(c["code"]): str(c.get("name") or "") for c in cast(list[dict[str, Any]], courses_yaml.get("courses") or [])}
    next_exam: dict[str, dict[str, Any]] = {}
    for e in exams_ahead:
        next_exam.setdefault(str(e["course"]), e)
    out: dict[str, dict[str, Any]] = {}
    for c in dict.fromkeys([*next_exam, *raw]):
        item = dict(raw.get(c) or {})
        given = cast(list[dict[str, Any]], item.pop("links", None) or [])
        exam = next_exam.get(c)
        sheet = str(rules.get(c, {}).get("sheet") or "")
        item.setdefault("name", names.get(c, ""))
        item.update(links=[doc_link(preview, x) for x in given], sheet_rule=SHEET_RULES.get(sheet, ""),
                    exam_id=exam["id"] if exam else None,
                    materials=materials_for(c, exam["id"] if exam else None, sheet == "own"))
        out[c] = item
    return out


# ---------- the log ----------

def log(con: sqlite3.Connection, kind: str, course: str | None, block_id: str | None, started_at: str | None,
        mins: float, status: str | None, score: str | None, note: str) -> int:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    cur = con.execute(
        "INSERT INTO study_log (block_id, course, kind, started_at, minutes, status, score, note, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (block_id, course, kind, started_at, max(0.0, float(mins)), status, score, note.strip()[:2000], now()))
    return int(cur.lastrowid or 0)


def entries(con: sqlite3.Connection, since: str) -> list[dict[str, Any]]:
    return [dict(r) for r in con.execute("SELECT * FROM study_log WHERE created_at >= ? ORDER BY created_at DESC",
                                         (since,))]


def totals(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Minutes actually studied per course (sessions only)."""
    out: dict[str, float] = {}
    for r in rows:
        if r["kind"] == "session" and r.get("course"):
            out[str(r["course"])] = out.get(str(r["course"]), 0.0) + float(r["minutes"] or 0)
    return {k: round(v) for k, v in out.items()}
