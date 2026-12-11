"""Guides proposed from a chat (Aman, 2026-11-20): a claude.ai session can write a guide but can't reach the
tailnet, so it files nothing itself. It writes the PDF into the laptop's `C:\\Helios\\Sources\\.inbox` (connected in
the desktop app; Syncthing carries it to the vault's Sources/ on the Obelisk in seconds) and proposes the guide's
manifest through `mnemosyne_guide_submit`. The proposal waits on /review with the PDF and its sections; File files it
in Paperless and builds its decks exactly as `scripts/guide.py publish` does, and Reject drops it. Nothing changes
before that tap (invariant 7: cloud-facing tools only propose). docs/security/guide-submit.md has the review.

- **The file** is named, never sent: a path inside the inbox, a PDF, under `MAX_BYTES`, no links. Its sha256 is pinned
  when proposed, so filing refuses a file that changed since.
- **The manifest** is guide.yaml as JSON, checked by `guides.from_manifest` (its names become deck names), and every
  section's note ids must exist in Anki.
- **Cards** are proposed separately, through `mnemosyne_propose_cards`, each tagged `src::guide::<slug>::s<n>` with
  `SourceLink: "{doc}"`; filing the guide fills that link in on every one still waiting (`link_drafts`).
"""

import hashlib
import json
import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, cast

from mnemosyne import guides, pagelink
from mnemosyne.ledger.db import now

INBOX = ".inbox"
FILED = "filed"
MAX_BYTES = 60 * 1024 * 1024
MAX_WAITING = 10


class ProposalError(ValueError):
    pass


def _items(x: object) -> list[Any]:
    return cast(list[Any], x) if isinstance(x, list) else []


def _sections(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [cast(dict[str, Any], s) for s in _items(manifest.get("sections")) if isinstance(s, dict)]


@dataclass(frozen=True)
class Proposal:
    id: str
    slug: str
    title: str
    manifest: dict[str, Any]
    pdf: str
    sha256: str
    size: int
    note: str
    status: str
    doc_id: int | None
    error: str | None
    created_at: str
    decided_at: str | None

    def view(self) -> dict[str, Any]:
        sections = [{"n": s.get("n"), "name": s.get("name"), "page": s.get("page"), "notes": len(_items(s.get("notes")))}
                    for s in _sections(self.manifest)]
        return {"id": self.id, "slug": self.slug, "title": self.title, "deck": self.manifest.get("deck"),
                "exam": self.manifest.get("exam"), "courses": self.manifest.get("courses") or [], "pdf": self.pdf,
                "size": self.size, "note": self.note, "status": self.status, "doc_id": self.doc_id,
                "error": self.error, "created_at": self.created_at, "decided_at": self.decided_at,
                "sections": sections}


def inbox_file(inbox: Path, name: str) -> Path:
    """The PDF a proposal names: a plain file directly in the inbox (not in filed/, not a link), ending .pdf."""
    raw = name.replace("\\", "/").strip()
    raw = raw.removeprefix(f"{INBOX}/").removeprefix(f"Sources/{INBOX}/")   # forgiving about the prefix a chat adds
    if not raw or "/" in raw or raw in (".", "..") or not raw.lower().endswith(".pdf"):
        raise ProposalError(f"pdf {name!r}: the file's name in {INBOX}/, like 'why-light.pdf'")
    path = inbox / raw
    if path.is_symlink():
        raise ProposalError(f"pdf {name!r} is a link; put the file itself in {INBOX}/")
    root = inbox.resolve()
    if path.resolve().parent != root:
        raise ProposalError(f"pdf {name!r} is outside {INBOX}/")
    if not path.is_file():
        raise ProposalError(f"no {raw!r} in {INBOX}/ yet: if it was just written, give Syncthing a minute and retry")
    return path


def read_pdf(path: Path) -> bytes:
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise ProposalError(f"{path.name} is {size / 1e6:.0f} MB; the limit is {MAX_BYTES / 1e6:.0f} MB")
    data = path.read_bytes()
    if not data.lstrip()[:5].startswith(b"%PDF"):
        raise ProposalError(f"{path.name} isn't a PDF")
    return data


def _row(r: sqlite3.Row) -> Proposal:
    return Proposal(r["id"], r["slug"], r["title"], json.loads(r["manifest"]), r["pdf"], r["sha256"], int(r["size"]),
                    r["note"], r["status"], r["doc_id"], r["error"], r["created_at"], r["decided_at"])


def get(con: sqlite3.Connection, pid: str) -> Proposal | None:
    r = con.execute("SELECT * FROM guide_proposal WHERE id = ?", (pid,)).fetchone()
    return None if r is None else _row(r)


def listed(con: sqlite3.Connection, status: str | None = "waiting", limit: int = 50) -> list[Proposal]:
    if status is None:
        rows = con.execute("SELECT * FROM guide_proposal ORDER BY created_at DESC LIMIT ?", (limit,))
    else:
        rows = con.execute("SELECT * FROM guide_proposal WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                           (status, limit))
    return [_row(r) for r in rows]


def note_ids(manifest: dict[str, Any]) -> list[int]:
    return sorted({int(n) for s in _sections(manifest) for n in _items(s.get("notes"))})


def propose(con: sqlite3.Connection, inbox: Path, manifest: dict[str, Any], pdf: str, note: str,
            today: date) -> tuple[Proposal, bool]:
    """Hold a guide for Aman. The same slug and file proposed again while it waits is the same proposal (False);
    a changed one replaces the waiting one, which is withdrawn."""
    g = guides.from_manifest(manifest, today)          # raises GuideError: names become deck names
    path = inbox_file(inbox, pdf)
    data = read_pdf(path)
    sha = hashlib.sha256(data).hexdigest()
    waiting = [p for p in listed(con) if p.slug == g.slug]
    clean = json.loads(json.dumps(manifest, default=str))
    for p in waiting:
        if p.sha256 == sha and p.manifest == clean:
            return p, False
    if len(listed(con)) - len(waiting) >= MAX_WAITING:
        raise ProposalError(f"{MAX_WAITING} guides are already waiting for Aman; he files or rejects them first")
    stamp = now()
    for p in waiting:
        con.execute("UPDATE guide_proposal SET status = 'rejected', decided_by = 'claude', decided_at = ?,"
                    " decision_note = 'replaced by a newer proposal' WHERE id = ? AND status = 'waiting'", (stamp, p.id))
    pid = uuid.uuid4().hex[:6]
    con.execute("INSERT INTO guide_proposal (id, slug, title, manifest, pdf, sha256, size, note, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pid, g.slug, g.title, json.dumps(clean, ensure_ascii=False), path.name, sha, len(data),
                 note.strip()[:2000], stamp))
    found = get(con, pid)
    assert found is not None
    return found, True


def take(inbox: Path, p: Proposal) -> bytes:
    """The PDF to file: the same bytes Aman was shown, or an error."""
    data = read_pdf(inbox_file(inbox, p.pdf))
    if hashlib.sha256(data).hexdigest() != p.sha256:
        raise ProposalError(f"{p.pdf} changed after it was proposed; propose it again")
    return data


def decide(con: sqlite3.Connection, pid: str, status: str, by: str, note: str = "", doc_id: int | None = None,
           error: str | None = None) -> bool:
    cur = con.execute("UPDATE guide_proposal SET status = ?, decided_by = ?, decision_note = ?, doc_id = ?, error = ?,"
                      " decided_at = ? WHERE id = ? AND status IN ('waiting', 'failed')",
                      (status, by, note.strip()[:2000], doc_id, error, now(), pid))
    return cur.rowcount > 0


def file_away(inbox: Path, p: Proposal) -> str | None:
    """Move a filed guide's PDF to .inbox/filed/ (a name taken there gets the proposal id). Best effort."""
    src = inbox / p.pdf
    if not src.is_file() or src.is_symlink():
        return None
    dest_dir = inbox / FILED
    dest_dir.mkdir(exist_ok=True)
    dest = dest_dir / p.pdf
    if dest.exists():
        dest = dest_dir / f"{src.stem}-{p.id}{src.suffix}"
    src.rename(dest)
    return f"{INBOX}/{FILED}/{dest.name}"


def link_drafts(con: sqlite3.Connection, slug: str, link: str) -> int:
    """Cards proposed for the guide before it was filed carry `SourceLink: "{doc}"` (or nothing): point every one
    still waiting at the filed guide, at the page its Source names. Approved and written cards aren't touched."""
    tag = f'"src::guide::{slug}::s'
    changed = 0
    rows = con.execute("SELECT id, fields_json FROM card_draft WHERE status = 'pending' AND tags_json LIKE ?",
                       (f"%{tag}%",)).fetchall()
    for r in rows:
        fields: dict[str, Any] = json.loads(r["fields_json"])
        if "SourceLink" not in fields or fields["SourceLink"] not in ("", "{doc}"):
            continue
        fields["SourceLink"] = pagelink.at_page(link, pagelink.page_in(str(fields.get("Source", ""))))
        con.execute("UPDATE card_draft SET fields_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(fields, ensure_ascii=False), now(), r["id"]))
        changed += 1
    return changed


def pending_cards(con: sqlite3.Connection, slug: str) -> dict[int, int]:
    """Cards proposed for each section that wait for Aman's review."""
    out: dict[int, int] = {}
    pattern = re.compile(rf"^src::guide::{re.escape(slug)}::s(\d+)$")
    for r in con.execute("SELECT tags_json FROM card_draft WHERE status = 'pending' AND tags_json LIKE ?",
                         (f'%"src::guide::{slug}::s%',)):
        for t in json.loads(r["tags_json"]):
            if m := pattern.match(str(t)):
                out[int(m[1])] = out.get(int(m[1]), 0) + 1
    return out
