"""The source watch (metis D-024; docs/design/source-watch.md): the documents and drifting facts his cards rest on,
polled politely, and a change turned into a decision per card.

Each source in config/watch.yaml has a detector, cheapest first: eCFR's versions API, the Federal Register's
documents under a RIN, the set of matching links on a page, a file's bytes (behind ETag/Last-Modified), a version
string on a page, or a dated reminder for what can't be fetched (paid standards, logins). Facts with no page cheap
enough to poll come due on an interval.

When a source's version moves past the one held:
1. the new copy is kept beside the old: a Paperless-held source gets it as a new version; a Calibre-held one is
   staged in the sources dir for adding;
2. the changed sections are found (eCFR names them; a book's PDF is compared section by section);
3. the cards resting on them are listed (src::book::<slug>::s… tags, the source's watch::<key> tag, its `cards`
   search), each a decision on /review: still true, edit (in place, history kept), or retire (tag watch::retired;
   he suspends on Desktop);
4. Telegram gets one notice (the outbox, batch_id watch:<event>), and the weekly audit carries what's undecided.

A failed poll is never a change: it's logged, retried with backoff, and flagged in the weekly audit after
`fail_flag` failures in a row. Nothing here writes to Anki except the edit or retire he presses.
"""

import asyncio
import hashlib
import json
import re
import sqlite3
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol, cast
from urllib.parse import urljoin, urlsplit

import httpx
import pymupdf  # pyright: ignore[reportMissingTypeStubs]
import structlog
import yaml

from mnemosyne.anki.core_client import Caller, Core
from mnemosyne.cards import Schema, safe_math
from mnemosyne.ingest import books
from mnemosyne.ledger.db import now
from mnemosyne.merge import note_fields, note_tags, rewrite_note
from mnemosyne.schedule.leech import Case, check_rewrite

log = structlog.get_logger()

DETECTORS = frozenset({"ecfr", "federal-register", "link", "file", "version", "reminder"})
ECFR = "https://www.ecfr.gov"
FEDERAL_REGISTER = "https://www.federalregister.gov/api/v1/documents.json"
RETIRED = "watch::retired"
MAX_CARDS = 200          # cards listed per change; more than this and the notice says so
SECTION = re.compile(r"^(?:§\s*)?(\d+(?:\.\d+)+)(?!\.?\d)")


class WatchError(RuntimeError):
    """A poll that didn't work: never a change."""


# ---------- the registry ----------

@dataclass(frozen=True)
class Source:
    key: str
    name: str
    detector: str
    every: int
    baseline: str | None = None
    url: str | None = None
    page: str | None = None
    pattern: str | None = None
    title: int | None = None
    part: str | None = None
    rin: str | None = None
    book: str | None = None
    paperless: int | None = None
    cards: str | None = None
    check: str | None = None
    note: str | None = None


@dataclass(frozen=True)
class Fact:
    key: str
    claim: str
    every: int
    cards: str | None = None
    check: str | None = None


@dataclass(frozen=True)
class Config:
    user_agent: str
    host_gap_s: float
    fail_flag: int
    sources: tuple[Source, ...]
    facts: tuple[Fact, ...]

    @classmethod
    def load(cls, path: Path) -> "Config":
        raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        listed: list[dict[str, Any]] = raw.get("sources") or []
        def text(v: Any) -> Any:   # YAML reads a part number or a version like 2027 as an int
            return str(v) if v is not None else None

        sources = tuple(Source(**{k: (text(v) if k in ("baseline", "part", "rin") else v) for k, v in s.items()})
                        for s in listed)
        given: list[dict[str, Any]] = raw.get("facts") or []
        facts = tuple(Fact(**f) for f in given)
        keys = [s.key for s in sources] + [f.key for f in facts]
        if len(keys) != len(set(keys)):
            raise ValueError("watch.yaml: a key is used twice")
        for s in sources:
            if s.detector not in DETECTORS:
                raise ValueError(f"watch.yaml: {s.key} has an unknown detector {s.detector!r}")
            need = {"ecfr": ("title", "part"), "federal-register": ("rin",), "link": ("page", "pattern"),
                    "file": ("url",), "version": ("page", "pattern"), "reminder": ()}[s.detector]
            if missing := [n for n in need if getattr(s, n) is None]:
                raise ValueError(f"watch.yaml: {s.key} ({s.detector}) needs {', '.join(missing)}")
        return cls(str(raw.get("user_agent") or "mnemosyne-source-watch/1.0"), float(raw.get("host_gap_s", 1.0)),
                   int(raw.get("fail_flag", 3)), sources, facts)

    def source(self, key: str) -> Source | None:
        return next((s for s in self.sources if s.key == key), None)

    def fact(self, key: str) -> Fact | None:
        return next((f for f in self.facts if f.key == key), None)


# ---------- fetching, politely ----------

class Fetch:
    """One HTTP client for a run: an honest User-Agent naming no person, compressed responses, and a gap between two
    requests to one host. Any status but 2xx or 304 is a WatchError."""

    def __init__(self, user_agent: str, host_gap_s: float = 1.0, transport: httpx.AsyncBaseTransport | None = None,
                 timeout: float = 60.0) -> None:
        self.gap = host_gap_s
        self.last: dict[str, float] = {}
        self.client = httpx.AsyncClient(headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"},
                                        follow_redirects=True, timeout=timeout, transport=transport)
        self.requests: list[str] = []

    async def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
        host = urlsplit(url).netloc
        wait = self.last.get(host, 0.0) + self.gap - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self.last[host] = time.monotonic()
        self.requests.append(url)
        try:
            r = await self.client.get(url, headers=headers or {})
        except httpx.HTTPError as e:
            raise WatchError(f"{type(e).__name__}: {e}") from e
        if r.status_code != 304 and not 200 <= r.status_code < 300:
            raise WatchError(f"HTTP {r.status_code} from {host}")
        return r

    async def aclose(self) -> None:
        await self.client.aclose()


@dataclass(frozen=True)
class Seen:
    """What a poll found. version None: the server said not modified, so the held version stands."""
    version: str | None
    sections: tuple[str, ...] | None = None        # changed sections, when the detector knows them
    detail: dict[str, Any] = field(default_factory=dict[str, Any])
    body: bytes | None = None                      # the new file, to keep
    filename: str | None = None
    etag: str | None = None
    last_modified: str | None = None


# ---------- detectors ----------

async def ecfr(f: Fetch, s: Source, held: str | None, today: date) -> Seen:
    """The part's latest amendment date (on or before today), and the sections amended after the held one."""
    r = await f.get(f"{ECFR}/api/versioner/v1/versions/title-{s.title}.json?part={s.part}")
    versions: list[dict[str, Any]] = r.json().get("content_versions") or []
    dated = [v for v in versions if str(v.get("amendment_date") or "") <= today.isoformat()]
    if not dated:
        raise WatchError("eCFR listed no versions")
    latest = max(str(v["amendment_date"]) for v in dated)
    changed = sorted({str(v["identifier"]) for v in dated if held is not None and str(v["amendment_date"]) > held},
                     key=section_key)
    names = {str(v["identifier"]): re.sub(r"\s+", " ", str(v.get("name") or "")).strip() for v in dated
             if str(v["identifier"]) in changed}
    return Seen(latest, tuple(changed), {"names": names, "url": f"{ECFR}/current/title-{s.title}/part-{s.part}"})


async def federal_register(f: Fetch, s: Source) -> Seen:
    """The documents published under the RIN, newest first; version = the newest one's document number."""
    q = (f"{FEDERAL_REGISTER}?conditions[regulation_id_number]={s.rin}&order=newest&per_page=20"
         "&fields[]=document_number&fields[]=type&fields[]=publication_date&fields[]=title&fields[]=html_url"
         "&fields[]=pdf_url")
    docs: list[dict[str, Any]] = (await f.get(q)).json().get("results") or []
    if not docs:
        raise WatchError(f"the Federal Register lists nothing under RIN {s.rin}")
    return Seen(str(docs[0]["document_number"]), None, {"documents": docs[:5]})


async def links(f: Fetch, s: Source) -> Seen:
    r = await f.get(s.page or "")
    found = sorted({m.group(0) for m in re.finditer(s.pattern or "", r.text)})
    if not found:
        raise WatchError("the link pattern matched nothing (the page may have been redesigned)")
    return Seen(" ".join(found), None, {"links": found})


async def file(f: Fetch, s: Source, etag: str | None, last_modified: str | None) -> Seen:
    """A conditional GET; when the server sends the file, its SHA-256 is the version (a new ETag over the same bytes
    is no change)."""
    headers = {k: v for k, v in (("If-None-Match", etag), ("If-Modified-Since", last_modified)) if v}
    r = await f.get(s.url or "", headers)
    if r.status_code == 304:
        return Seen(None, etag=etag, last_modified=last_modified)
    body = r.content
    if not body:
        raise WatchError("the server sent an empty file")
    name = Path(urlsplit(str(r.url)).path).name or f"{s.key}.pdf"
    return Seen(hashlib.sha256(body).hexdigest(), None, {"bytes": len(body)}, body, name,
                r.headers.get("ETag"), r.headers.get("Last-Modified"))


async def version(f: Fetch, s: Source) -> Seen:
    r = await f.get(s.page or "")
    found: list[str] = [m if isinstance(m, str) else m[0] for m in re.findall(s.pattern or "", r.text)]
    if not found:
        raise WatchError("the version pattern matched nothing (the page may have been redesigned)")
    return Seen(max(found), None, {"seen": sorted(set(found))})


async def poll(f: Fetch, s: Source, held: str | None, etag: str | None, last_modified: str | None,
               today: date) -> Seen:
    match s.detector:
        case "ecfr":
            return await ecfr(f, s, held, today)
        case "federal-register":
            return await federal_register(f, s)
        case "link":
            return await links(f, s)
        case "file":
            return await file(f, s, etag, last_modified)
        case "version":
            return await version(f, s)
        case _:
            raise WatchError(f"{s.detector} sources aren't polled")


async def fetch_new(f: Fetch, s: Source, seen: Seen, held: str | None) -> tuple[bytes | None, str | None]:
    """The new document itself, for the sources whose poll didn't already bring it: a link that changed, or the
    newest Federal Register document. None when there's nothing to download (eCFR is re-rendered on the laptop)."""
    if seen.body is not None:
        return seen.body, seen.filename
    url: str | None = None
    if s.detector == "link":
        new = sorted(set(seen.detail.get("links") or []) - set((held or "").split()))
        url = urljoin(s.page or "", new[0]) if new else None
    elif s.detector == "federal-register":
        docs: list[dict[str, Any]] = seen.detail.get("documents") or []
        url = str(docs[0].get("pdf_url") or "") or None if docs else None
    if not url:
        return None, None
    r = await f.get(url)
    return r.content, Path(urlsplit(str(r.url)).path).name or f"{s.key}.pdf"


# ---------- sections and cards ----------

def section_key(sec: str) -> tuple[int | str, ...]:
    return tuple(int(p) if p.isdigit() else p for p in re.split(r"[.\-]", sec))


def pdf_sections(pdf: Path, book: books.Book) -> dict[str, str]:
    """Each numbered section's text, by the book's outline: a section runs to the next outline entry's page, so
    two sections sharing a page both see what changed on it (it may over-report; it never under-reports)."""
    toc, n = books.book_outline(pdf, book)
    doc: Any = pymupdf.open(pdf)  # pyright: ignore[reportUnknownMemberType]
    try:
        pages = [re.sub(r"\s+", " ", str(doc[i].get_text())).strip() for i in range(n)]
    finally:
        doc.close()
    out: dict[str, str] = {}
    for i, (_, title, first) in enumerate(toc):
        m = SECTION.match(title)
        if not m:
            continue
        last = next((p for _, _, p in toc[i + 1:] if p > first), n + 1) - 1
        out[m[1]] = " ".join(pages[first - 1:max(first, last)])
    return out


def changed_sections(old: dict[str, str], new: dict[str, str]) -> tuple[str, ...]:
    """Sections whose text differs, plus sections added or removed."""
    return tuple(sorted((k for k in old.keys() | new.keys() if old.get(k) != new.get(k)), key=section_key))


def card_queries(s: Source | Fact, slug: str | None, sections: tuple[str, ...] | None) -> list[tuple[str, str]]:
    """(Anki search, why it matched) for the cards a change touches. A section matches its own tag, its subsections'
    (s6-4-*), and readings of its whole chapter (ch6); no sections known means every card from the book."""
    out = [(f"tag:watch::{s.key}", f"watch::{s.key}")]
    if s.cards:
        out.append((s.cards, s.cards))
    if slug:
        if sections:
            chapters: set[str] = set()
            for sec in sections:
                t = "s" + sec.replace(".", "-")
                out += [(f"tag:src::book::{slug}::{t}", sec), (f"tag:src::book::{slug}::{t}-*", sec)]
                chapters.add(sec.split(".")[0])
            out += [(f"tag:src::book::{slug}::ch{c}", f"chapter {c}") for c in sorted(chapters, key=section_key)]
        else:
            out.append((f"tag:src::book::{slug}::*", "the whole book"))
    return out


async def note_ids(c: Caller, query: str, cap: int = MAX_CARDS) -> list[int]:
    ids: list[int] = []
    offset = 0
    while len(ids) < cap:
        page = await c.call("anki_notes_search", {"query": query, "offset": offset, "limit": 100})
        items: list[dict[str, Any]] = page.get("items") or []
        ids += [int(i["id"]) for i in items]
        if not page.get("has_more") or not items:
            break
        offset += len(items)
    return ids[:cap]


async def list_cards(con: sqlite3.Connection, c: Caller, event_id: int, queries: list[tuple[str, str]]) -> int:
    """Put each note the queries find into watch_review (once per event). Returns how many are listed."""
    matched: dict[int, str] = {}
    for query, why in queries:
        for nid in await note_ids(c, query):
            matched.setdefault(nid, why)
    for nid, why in list(matched.items())[:MAX_CARDS]:
        note = await c.call("anki_notes_get", {"note_id": nid})
        fields = note_fields(note)
        cids: list[Any] = note.get("card_ids") or []
        deck = "Core"
        if cids:
            card = await c.call("anki_cards_get", {"card_id": int(cids[0])})
            deck = str(card.get("deck_name") or card.get("deck") or deck)
        con.execute("INSERT OR IGNORE INTO watch_review (event_id, note_id, mnemosyne_id, note_type, deck, fields_json,"
                    " tags_json, matched) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (event_id, nid, fields.get("MnemosyneID") or None, str(note.get("note_type_name") or ""), deck,
                     json.dumps(fields), json.dumps(note_tags(note)), why))
    con.execute("UPDATE watch_event SET cards_listed = 1, detail_json = json_set(detail_json, '$.cards_found', ?)"
                " WHERE id = ?", (len(matched), event_id))
    return len(matched)


# ---------- state ----------

def state(con: sqlite3.Connection, key: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = con.execute("SELECT * FROM watch_state WHERE key = ?", (key,)).fetchone()
    return row


def due(row: sqlite3.Row | None, every: int, at: datetime) -> bool:
    """Never checked, or `every` days since. After a failure it's tried again sooner, backing off: 2, 4, 8 … days,
    never later than its own interval."""
    if row is None or row["checked_at"] is None:
        return True
    wait = min(every, 2 ** int(row["failures"])) if row["failures"] else every
    return datetime.fromisoformat(str(row["checked_at"])) + timedelta(days=wait) - timedelta(hours=2) <= at


def save_state(con: sqlite3.Connection, key: str, *, version: str | None, etag: str | None = None,
               last_modified: str | None = None, ok: bool, error: str | None = None) -> None:
    t = now()
    con.execute(
        "INSERT INTO watch_state (key, version, etag, last_modified, checked_at, ok_at, failures, error)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (key) DO UPDATE SET"
        " version = COALESCE(excluded.version, watch_state.version),"
        " etag = CASE WHEN ? THEN excluded.etag ELSE watch_state.etag END,"
        " last_modified = CASE WHEN ? THEN excluded.last_modified ELSE watch_state.last_modified END,"
        " checked_at = excluded.checked_at,"
        " ok_at = COALESCE(excluded.ok_at, watch_state.ok_at),"
        " failures = CASE WHEN ? THEN 0 ELSE watch_state.failures + 1 END,"
        " error = excluded.error",
        (key, version, etag, last_modified, t, t if ok else None, 0 if ok else 1, error, ok, ok, ok))


def open_event(con: sqlite3.Connection, key: str, kind: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = con.execute(
        "SELECT * FROM watch_event WHERE key = ? AND kind = ? AND status = 'open' ORDER BY id DESC LIMIT 1",
        (key, kind)).fetchone()
    return row


def add_event(con: sqlite3.Connection, key: str, kind: str, name: str, *, old: str | None = None,
              new: str | None = None, sections: tuple[str, ...] | None = None,
              detail: dict[str, Any] | None = None, kept: str | None = None) -> int:
    cur = con.execute(
        "INSERT INTO watch_event (key, kind, name, old_version, new_version, sections_json, detail_json, kept,"
        " detected_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (key, kind, name, old, new, json.dumps(list(sections or ())), json.dumps(detail or {}), kept, now()))
    return int(cur.lastrowid or 0)


# ---------- keeping the new copy ----------

class Keeper(Protocol):
    async def new_version(self, doc_id: int, pdf: bytes, filename: str, label: str | None = None) -> str: ...


async def keep(s: Source, body: bytes | None, filename: str | None, new: str, paperless: Keeper | None,
               stage: Path | None, today: date) -> str:
    """Where the new copy went, in words for the notice. The old one always stays: Paperless keeps every version, and
    a staged file sits beside Calibre's until it's added."""
    if s.detector == "ecfr":
        return (f"re-render on the laptop (uv run --with pymupdf python scripts/cfr_pdf.py OUT {s.title}:{s.part}) and "
                f"add it to Calibre beside the old part")
    if body is None:
        return "not kept: there was no file to download"
    if s.paperless is not None and paperless is not None:
        try:
            await paperless.new_version(s.paperless, body, filename or f"{s.key}.pdf", f"watch {today} {new[:16]}")
            return f"added to Paperless #{s.paperless} as a new version (the old versions stay)"
        except Exception as e:  # noqa: BLE001 -- the change is still raised; the notice says the copy wasn't kept
            log.warning("watch_keep_failed", key=s.key, error=str(e)[:200])
            return f"NOT kept: Paperless refused the new version ({str(e)[:120]})"
    if stage is not None:
        path = stage / s.key / f"{today.isoformat()}-{filename or s.key + '.pdf'}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        where = f"books.yaml {s.book}, beside the old copy in Calibre" if s.book else "Paperless or Calibre"
        return f"staged at media/sources/{s.key}/{path.name}: add it to {where}"
    return "not kept: no sources dir is set"


def book_diff(s: Source, body: bytes | None, shelf: Callable[[str], tuple[books.Book, Path] | None]) -> \
        tuple[str, ...] | None:
    """The sections that differ between the copy in Calibre and the new file, when the source is a book with an
    outline. None when it can't be told (no book, no file, no outline): then every card from the book is listed."""
    if s.book is None or body is None:
        return None
    found = shelf(s.book)
    if found is None:
        return None
    book, old = found
    try:
        with tempfile.TemporaryDirectory() as tmp:
            new = Path(tmp) / "new.pdf"
            new.write_bytes(body)
            before, after = pdf_sections(old, book), pdf_sections(new, book)
    except Exception as e:  # noqa: BLE001 -- a diff that fails lists every card instead
        log.warning("watch_diff_failed", key=s.key, error=str(e)[:200])
        return None
    return changed_sections(before, after) if before and after else None


# ---------- the run ----------

@dataclass
class Watch:
    con: sqlite3.Connection
    cfg: Config
    core: Caller | None = None
    paperless: Keeper | None = None
    stage: Path | None = None                                       # the sources dir (staged new copies)
    catalog: dict[str, books.Book] = field(default_factory=dict[str, books.Book])   # books.yaml
    shelf: Callable[[str], tuple[books.Book, Path] | None] = lambda _key: None
    transport: httpx.AsyncBaseTransport | None = None               # tests


async def run(w: Watch, today: date, dry_run: bool = False, only: str | None = None,
              at: datetime | None = None) -> dict[str, Any]:
    """Poll every source that's due (or just `only`), raise changes and due reminders, and list the cards each change
    touches. Dry run: the same polls, and a report of what would happen; nothing is written anywhere."""
    at = at or datetime.now(UTC)
    summary: dict[str, Any] = {"polled": 0, "unchanged": 0, "baselined": 0, "changed": [], "failed": [], "due": [],
                               "listed": 0, "dry_run": dry_run}
    f = Fetch(w.cfg.user_agent, w.cfg.host_gap_s, w.transport)
    try:
        for s in w.cfg.sources:
            if only and s.key != only:
                continue
            row = state(w.con, s.key)
            if s.detector == "reminder":
                if row is None:      # first sight: it comes due `every` days from now
                    summary["baselined"] += 1
                    if not dry_run:
                        save_state(w.con, s.key, version=None, ok=True)
                elif due(row, s.every, at) and open_event(w.con, s.key, "due") is None:
                    summary["due"].append(s.key)
                    if not dry_run:
                        add_event(w.con, s.key, "due", s.name, detail={"check": s.check, "every": s.every})
                        save_state(w.con, s.key, version=None, ok=True)
                continue
            if not only and not due(row, s.every, at):
                continue
            await poll_one(w, f, s, row, today, dry_run, summary)
        for fact in w.cfg.facts:
            if only and fact.key != only:
                continue
            row = state(w.con, fact.key)
            if row is None:
                summary["baselined"] += 1
                if not dry_run:
                    save_state(w.con, fact.key, version=None, ok=True)
            elif due(row, fact.every, at) and open_event(w.con, fact.key, "due") is None:
                summary["due"].append(fact.key)
                if not dry_run:
                    eid = add_event(w.con, fact.key, "due", fact.claim, detail={"check": fact.check,
                                                                                "every": fact.every})
                    save_state(w.con, fact.key, version=None, ok=True)
                    await list_for(w, eid, card_queries(fact, None, None), summary)
        if not dry_run:
            await relist(w, summary)
    finally:
        await f.aclose()
    summary["requests"] = len(f.requests)
    log.info("watch_run", **{k: (len(cast(list[Any], v)) if isinstance(v, list) else v) for k, v in summary.items()})
    return summary


async def poll_one(w: Watch, f: Fetch, s: Source, row: sqlite3.Row | None, today: date, dry_run: bool,
                   summary: dict[str, Any]) -> None:
    held = (row["version"] if row is not None and row["version"] else None) or s.baseline
    etag = row["etag"] if row is not None else None
    lm = row["last_modified"] if row is not None else None
    summary["polled"] += 1
    try:
        seen = await poll(f, s, held, etag, lm, today)
    except WatchError as e:
        summary["failed"].append({"key": s.key, "error": str(e)})
        log.warning("watch_poll_failed", key=s.key, error=str(e))
        if not dry_run:
            save_state(w.con, s.key, version=None, ok=False, error=str(e)[:500])
        return
    if seen.version is None or seen.version == held:
        summary["unchanged"] += 1
        if not dry_run:
            save_state(w.con, s.key, version=held, etag=seen.etag, last_modified=seen.last_modified, ok=True)
        return
    if held is None:
        summary["baselined"] += 1
        if not dry_run:
            save_state(w.con, s.key, version=seen.version, etag=seen.etag, last_modified=seen.last_modified, ok=True)
        return
    try:
        body, filename = await fetch_new(f, s, seen, held)
    except WatchError as e:
        body, filename = None, None
        log.warning("watch_fetch_new_failed", key=s.key, error=str(e))
    sections = seen.sections if s.detector == "ecfr" else book_diff(s, body, w.shelf)
    change = {"key": s.key, "old": held, "new": seen.version, "sections": list(sections or ())}
    summary["changed"].append(change)
    if dry_run:
        return
    kept = await keep(s, body, filename, seen.version, w.paperless, w.stage, today)
    eid = add_event(w.con, s.key, "change", s.name, old=held, new=seen.version, sections=sections,
                    detail={**seen.detail, "note": s.note}, kept=kept)
    save_state(w.con, s.key, version=seen.version, etag=seen.etag, last_modified=seen.last_modified, ok=True)
    book = w.catalog.get(s.book) if s.book else None
    await list_for(w, eid, card_queries(s, book.slug if book else None, sections), summary)


async def list_for(w: Watch, event_id: int, queries: list[tuple[str, str]], summary: dict[str, Any]) -> None:
    if w.core is None:
        return
    w.con.execute("UPDATE watch_event SET detail_json = json_set(detail_json, '$.queries', json(?)) WHERE id = ?",
                  (json.dumps(queries), event_id))
    try:
        summary["listed"] += await list_cards(w.con, w.core, event_id, queries)
    except Exception as e:  # noqa: BLE001 -- anki-core down: the event stays, listed on a later run
        log.warning("watch_cards_unlisted", event_id=event_id, error=str(e)[:200])


async def relist(w: Watch, summary: dict[str, Any]) -> None:
    """Open events whose cards weren't listed (anki-core was down): try again."""
    rows = w.con.execute("SELECT id, detail_json FROM watch_event WHERE status = 'open' AND cards_listed = 0"
                         " AND kind IN ('change', 'due')").fetchall()
    for r in rows:
        queries = json.loads(r["detail_json"]).get("queries")
        if queries:
            await list_for(w, int(r["id"]), [(str(q), str(why)) for q, why in queries], summary)


# ---------- decisions ----------

def plain_row(r: sqlite3.Row) -> dict[str, Any]:
    """A row's columns, without the *_json ones (the caller decodes those)."""
    return {k: r[k] for k in r.keys() if not k.endswith("_json")}  # noqa: SIM118 -- sqlite3.Row has no __iter__ of keys


def reviews(con: sqlite3.Connection, event_id: int, status: str | None = "proposed") -> list[dict[str, Any]]:
    q = "SELECT * FROM watch_review WHERE event_id = ?" + (" AND status = ?" if status else "") + " ORDER BY id"
    rows = con.execute(q, (event_id, status) if status else (event_id,)).fetchall()
    return [{**plain_row(r), "fields": json.loads(r["fields_json"]),
             "tags": json.loads(r["tags_json"])} for r in rows]


def events(con: sqlite3.Connection, status: str | None = "open", since: str | None = None) -> list[dict[str, Any]]:
    where: list[str] = ["kind != 'test'"]
    args: list[str] = []
    if status:
        where.append("status = ?")
        args.append(status)
    if since:
        where.append("detected_at >= ?")
        args.append(since)
    rows = con.execute(f"SELECT * FROM watch_event WHERE {' AND '.join(where)} ORDER BY id DESC", args).fetchall()
    return [{**plain_row(r), "sections": json.loads(r["sections_json"]),
             "detail": json.loads(r["detail_json"]), "cards": reviews(con, int(r["id"]), "proposed")} for r in rows]


def close_if_done(con: sqlite3.Connection, event_id: int) -> bool:
    ev = con.execute("SELECT kind, cards_listed FROM watch_event WHERE id = ?", (event_id,)).fetchone()
    left = con.execute("SELECT COUNT(*) FROM watch_review WHERE event_id = ? AND status = 'proposed'",
                       (event_id,)).fetchone()[0]
    if ev is None or ev["kind"] != "change" or not ev["cards_listed"] or left:
        return False
    con.execute("UPDATE watch_event SET status = 'closed', closed_at = ? WHERE id = ?", (now(), event_id))
    return True


async def decide(con: sqlite3.Connection, core: Core, schema: Schema, review_id: int, verdict: str, by: str,
                 note: str = "", fields: dict[str, str] | None = None) -> dict[str, Any]:
    """Aman's verdict on one card: keep (still true; nothing changes), edit (rewritten in place, history kept), or
    retire (tagged watch::retired, so he can suspend it on Desktop: search tag:watch::retired)."""
    r = con.execute("SELECT * FROM watch_review WHERE id = ?", (review_id,)).fetchone()
    if r is None:
        raise LookupError("no such card in the watch")
    if r["status"] != "proposed":
        return {"status": r["status"], "already": True}
    done: dict[str, Any] = {}
    if verdict == "keep":
        status = "kept"
    elif verdict == "edit":
        if not fields:
            raise ValueError("an edit needs the new fields")
        if not r["mnemosyne_id"]:
            raise ValueError("this note has no MnemosyneID, so it can't be edited in place; edit it on Desktop")
        case = Case(0, 0, int(r["note_id"]), r["mnemosyne_id"], r["note_type"], r["deck"],
                    json.loads(r["fields_json"]), json.loads(r["tags_json"]), {}, 0, "", None, None, None, {}, [])
        merged, problems = check_rewrite(case, {k: safe_math(v) for k, v in fields.items()}, schema)
        if problems:
            raise ValueError("; ".join(problems))
        done = await rewrite_note(con, core, mid=str(r["mnemosyne_id"]), deck=str(r["deck"]),
                                  note_type=str(r["note_type"]), fields=merged, by=by,
                                  note=f"source watch: {note}".strip())
        status = "edited"
    elif verdict == "retire":
        await core.call("anki_notes_add_tags", {"note_ids": [int(r["note_id"])], "tags": [RETIRED],
                                                "idempotency_key": f"mn-watch-retire-{review_id}"})
        status = "retired"
    else:
        raise ValueError(f"unknown verdict {verdict!r}")
    con.execute("UPDATE watch_review SET status = ?, decided_at = ?, decided_by = ?, note = ? WHERE id = ?",
                (status, now(), by, note or None, review_id))
    closed = close_if_done(con, int(r["event_id"]))
    log.info("watch_decided", review=review_id, verdict=verdict, closed=closed)
    return {"status": status, "event_closed": closed, **done}


def rechecked(con: sqlite3.Connection, key: str, by: str) -> bool:
    """A reminder or fact checked by hand: its due event closes (cards still waiting are left as still true) and
    it comes due again after its interval."""
    ev = open_event(con, key, "due")
    if ev is None:
        return False
    con.execute("UPDATE watch_review SET status = 'kept', decided_at = ?, decided_by = ? WHERE event_id = ?"
                " AND status = 'proposed'", (now(), by, int(ev["id"])))
    con.execute("UPDATE watch_event SET status = 'closed', closed_at = ? WHERE id = ?", (now(), int(ev["id"])))
    save_state(con, key, version=None, ok=True)
    return True


# ---------- Telegram and the weekly audit ----------

def notice_text(ev: sqlite3.Row, cards: int, review_url: str) -> str:
    detail: dict[str, Any] = json.loads(ev["detail_json"])
    if ev["kind"] == "test":
        return "🧪 Source watch test: the watch can reach you here. Nothing changed."
    if ev["kind"] == "due":
        lines = [f"🔎 Time to recheck: {ev['name']}"]
        if detail.get("check"):
            lines.append(f"Check: {detail['check']}")
        if cards:
            lines.append(f"{cards} card{'s' if cards != 1 else ''} rest on it.")
        lines.append(f"Mark it rechecked (and decide any cards) on {review_url}")
        return "\n".join(lines)
    sections: list[str] = json.loads(ev["sections_json"])
    names: dict[str, str] = detail.get("names") or {}
    lines = [f"📜 Source changed: {ev['name']}", f"{ev['old_version'][:40]} → {ev['new_version'][:40]}"]
    if docs := detail.get("documents"):
        d = docs[0]
        lines.append(f"Newest: {d.get('type')} {d.get('publication_date')}: {d.get('title')} {d.get('html_url') or ''}")
    if sections:
        shown = [names.get(s) or s for s in sections[:8]]
        lines.append("Sections: " + "; ".join(shown) + (f" (+{len(sections) - 8} more)" if len(sections) > 8 else ""))
    if detail.get("url"):
        lines.append(str(detail["url"]))
    if ev["kept"]:
        lines.append(f"New copy: {ev['kept']}")
    if not ev["cards_listed"]:
        lines.append("Cards not listed yet (anki-core unreachable); the next run lists them.")
    else:
        lines.append(f"{cards} card{'s' if cards != 1 else ''} rest on it: still true, edit, or retire each on "
                     f"{review_url}" if cards else "No cards rest on it yet.")
    return "\n".join(lines)


def outbox(con: sqlite3.Connection, review_url: str) -> list[dict[str, Any]]:
    rows = con.execute("SELECT * FROM watch_event WHERE notified_at IS NULL ORDER BY id").fetchall()
    out: list[dict[str, Any]] = []
    for ev in rows:
        n = int(con.execute("SELECT COUNT(*) FROM watch_review WHERE event_id = ?", (ev["id"],)).fetchone()[0])
        if ev["kind"] == "change" and not ev["cards_listed"] and ev["detected_at"] > _ago(hours=20):
            continue   # give the next run a chance to list the cards before telling him
        out.append({"batch_id": f"watch:{ev['id']}", "text": notice_text(ev, n, review_url), "keyboard": []})
    return out


def _ago(hours: int) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours)).isoformat(timespec="seconds")


def mark_sent(con: sqlite3.Connection, batch_id: str, message_ref: str | None) -> None:
    eid = int(batch_id.removeprefix("watch:"))
    con.execute("UPDATE watch_event SET notified_at = ?, message_ref = ? WHERE id = ? AND notified_at IS NULL",
                (now(), message_ref, eid))
    con.execute("UPDATE watch_event SET status = 'closed', closed_at = ? WHERE id = ? AND kind = 'test'", (now(), eid))


def test_notice(con: sqlite3.Connection) -> int:
    return add_event(con, "test", "test", "Source watch test")


def weekly(con: sqlite3.Connection, cfg: Config, lo: str) -> dict[str, Any]:
    """The weekly audit's "sources" section: what changed this week, what's still undecided, what's failing, and
    what's due for a recheck."""
    failing = [{"key": str(r["key"]), "failures": int(r["failures"]), "error": r["error"], "last_ok": r["ok_at"]}
               for r in con.execute("SELECT * FROM watch_state WHERE failures >= ? ORDER BY key", (cfg.fail_flag,))]
    open_events = events(con, "open")
    return {
        "changed_this_week": [{k: e[k] for k in ("key", "name", "old_version", "new_version", "sections", "kept")}
                              for e in events(con, None, lo) if e["kind"] == "change"],
        "undecided": [{"key": e["key"], "name": e["name"], "cards": len(e["cards"]), "since": e["detected_at"]}
                      for e in open_events if e["kind"] == "change"],
        "due_for_recheck": [{"key": e["key"], "name": e["name"], "check": e["detail"].get("check"),
                             "cards": len(e["cards"]), "since": e["detected_at"]}
                            for e in open_events if e["kind"] == "due"],
        "failing": failing,
        "watched": len(cfg.sources) + len(cfg.facts),
    }
