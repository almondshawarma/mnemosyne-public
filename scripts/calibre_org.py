"""Organize his Calibre library from config/calibre.yaml: run on the Obelisk from ~/helios/mnemosyne.

    python3 scripts/calibre_org.py                       # dry run: every change, and books not yet classified
    python3 scripts/calibre_org.py --diff docs/runs/x.json   # also write the plan (and the snapshot it came from)
    python3 scripts/calibre_org.py --apply               # write it: calibredb as Calibre's user, shelves in app.db

It owns the subject:, kind: and course: tags (adds and removes only those), the fields a book's entry names
(authors, author_sort, series, identifiers), and the shelves listed in the config, to which it only adds. ai:* and
mnemosyne:* are calibre_tags.py's. Re-running is a no-op. docs/design/calibre-organization.md has the why.
Python 3.10 (the host's), PyYAML.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
CALIBRE = "helios-calibre-web-1"
LIBRARY = "/calibre-library"
APP_DB = "/config/app.db"
OWNED = ("subject:", "kind:", "course:")
FIELDS = ("authors", "author_sort", "series", "series_index")


# ---------- the plan (pure) ----------

def topic_names(topics: dict[str, Any]) -> set[str]:
    """'domain' and 'domain.branch' for every domain and branch of topics.yaml."""
    out: set[str] = set()
    for domain, body in (topics.get("domains") or {}).items():
        out.add(domain)
        if isinstance(body, dict):
            out |= {f"{domain}.{branch}" for branch in body}
        elif isinstance(body, list):
            out |= {f"{domain}.{leaf}" for leaf in body}
    return out


def courses_by_book(catalog: dict[str, Any]) -> dict[int, list[str]]:
    """Calibre id → the course codes books.yaml gives its entries ('course: MATH309' or a map of codes)."""
    out: dict[int, set[str]] = {}
    for b in (catalog.get("books") or {}).values():
        cid, course = b.get("calibre"), b.get("course")
        if cid is None or not course:
            continue
        out.setdefault(int(cid), set()).update([course] if isinstance(course, str) else list(course))
    return {k: sorted(v) for k, v in out.items()}


def check(cfg: dict[str, Any], names: set[str]) -> list[str]:
    """Config errors: an unknown kind or subject."""
    kinds, errors = set(cfg["kinds"]), []
    for cid, e in cfg["books"].items():
        if e.get("kind") not in kinds:
            errors.append(f"{cid}: kind {e.get('kind')!r} isn't one of {sorted(kinds)}")
        errors += [f"{cid}: subject {s!r} isn't in topics.yaml" for s in e.get("subjects") or [] if s not in names]
    return errors


def owned_tags(entry: dict[str, Any], courses: list[str]) -> list[str]:
    tags = [f"kind:{entry['kind']}"] + [f"course:{c}" for c in courses]
    for s in entry.get("subjects") or []:
        tags += [f"subject:{s.split('.')[0]}", f"subject:{s}"]
    return sorted(set(tags))


def new_tags(current: list[str], entry: dict[str, Any] | None, courses: list[str], drop: set[str]) -> list[str]:
    """His tags less the dropped ones, the ai:/mnemosyne: ones as they are, and this config's families. A book with
    no entry keeps whatever family tags it has (nothing to replace them with)."""
    keep = [t for t in current if t not in drop and (entry is None or not t.startswith(OWNED))]
    return sorted(set(keep) | set(owned_tags(entry, courses) if entry else []))


def plan_book(book: dict[str, Any], entry: dict[str, Any] | None, courses: list[str], drop: set[str]) -> dict[str, Any]:
    """The fields to set on one book (empty when it's already right)."""
    out: dict[str, Any] = {}
    tags = new_tags(list(book.get("tags") or []), entry, courses, drop)
    if sorted(book.get("tags") or []) != tags:
        out["tags"] = tags
    for field in FIELDS:
        if not entry or field not in entry:
            continue
        want, have = entry[field], book.get(field)
        if field == "series_index":
            if float(have or 0) != float(want):
                out[field] = float(want)
        elif (have or "") != want:
            out[field] = want
    if entry and entry.get("identifiers"):
        have = dict(book.get("identifiers") or {})
        if any(have.get(k) != str(v) for k, v in entry["identifiers"].items()):
            out["identifiers"] = {**have, **{k: str(v) for k, v in entry["identifiers"].items()}}
    return out


def plan_shelves(shelves: list[dict[str, Any]], tags_after: dict[int, list[str]],
                 on_shelf: dict[str, set[int]]) -> dict[str, list[int]]:
    """Shelf name → the books to add to it (add-only; a shelf not yet in Calibre-Web gets made)."""
    out: dict[str, list[int]] = {}
    for s in shelves:
        want = {cid for cid, tags in tags_after.items() if set(s["any"]) & set(tags)}
        add = sorted(want - on_shelf.get(s["name"], set()))
        if add:
            out[s["name"]] = add
    return out


# ---------- Calibre and Calibre-Web (I/O) ----------

def run(*cmd: str, stdin: str | None = None) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, input=stdin).stdout


def calibre_books() -> dict[int, dict[str, Any]]:
    raw = json.loads(run("docker", "exec", CALIBRE, "calibredb", "list", "--with-library", LIBRARY, "--for-machine",
                         "-f", "title,authors,author_sort,tags,series,series_index,identifiers"))
    out: dict[int, dict[str, Any]] = {}
    for b in raw:
        ids = b.get("identifiers") or {}
        out[int(b["id"])] = {**b, "identifiers": ids if isinstance(ids, dict) else {}}
    return out


SHELF_SQL = r"""
import json, sqlite3, sys, uuid
from datetime import datetime
op = json.loads(sys.stdin.read())
con = sqlite3.connect("__APP_DB__", timeout=30)
user = con.execute("SELECT id FROM user WHERE name = ?", (op["user"],)).fetchone()[0]
if op["write"]:
    now = datetime.utcnow().isoformat(sep=" ")
    with con:
        for name, books in op["add"].items():
            row = con.execute("SELECT id FROM shelf WHERE name = ? AND user_id = ?", (name, user)).fetchone()
            if row is None:
                cur = con.execute("INSERT INTO shelf (uuid, name, is_public, user_id, kobo_sync, created, last_modified)"
                                  " VALUES (?, ?, 0, ?, 0, ?, ?)", (str(uuid.uuid4()), name, user, now, now))
                sid = cur.lastrowid
            else:
                sid = row[0]
            top = con.execute('SELECT COALESCE(MAX("order"), 0) FROM book_shelf_link WHERE shelf = ?', (sid,)).fetchone()[0]
            for i, b in enumerate(books, 1):
                con.execute('INSERT INTO book_shelf_link (book_id, "order", shelf, date_added) VALUES (?, ?, ?, ?)',
                            (b, top + i, sid, now))
            con.execute("UPDATE shelf SET last_modified = ? WHERE id = ?", (now, sid))
out = {}
for name, sid in con.execute("SELECT name, id FROM shelf WHERE user_id = ?", (user,)):
    out[name] = sorted(r[0] for r in con.execute("SELECT book_id FROM book_shelf_link WHERE shelf = ?", (sid,)))
print(json.dumps(out))
""".replace("__APP_DB__", APP_DB)


def shelves_io(add: dict[str, list[int]], write: bool, user: str) -> dict[str, set[int]]:
    """Calibre-Web's shelves for `user` (after adding `add` when `write`), in one transaction inside its container."""
    raw = run("docker", "exec", "-i", CALIBRE, "python3", "-c", SHELF_SQL,
              stdin=json.dumps({"add": add, "write": write, "user": user}))
    return {k: set(v) for k, v in json.loads(raw).items()}


def set_metadata(cid: int, fields: dict[str, Any]) -> None:
    args: list[str] = []
    for k, v in fields.items():
        if k == "tags":
            v = ",".join(v)
        elif k == "identifiers":
            v = ",".join(f"{a}:{b}" for a, b in sorted(v.items()))
        elif k == "series_index":
            v = f"{v:g}"
        args += ["--field", f"{k}:{v}"]
    run("docker", "exec", "-u", "abc", CALIBRE, "calibredb", "set_metadata", "--with-library", LIBRARY, str(cid), *args)


def main() -> None:
    argv = sys.argv[1:]
    apply = "--apply" in argv
    diff = Path(argv[argv.index("--diff") + 1]) if "--diff" in argv else None
    cfg = yaml.safe_load((ROOT / "config" / "calibre.yaml").read_text(encoding="utf-8"))
    cfg["books"] = {int(k): v for k, v in cfg["books"].items()}
    names = topic_names(yaml.safe_load((ROOT / "config" / "topics.yaml").read_text(encoding="utf-8")))
    errors = check(cfg, names)
    if errors:
        sys.exit("config/calibre.yaml:\n  " + "\n  ".join(errors))
    courses = courses_by_book(yaml.safe_load((ROOT / "config" / "books.yaml").read_text(encoding="utf-8")))
    user = cfg.get("user", "aman")
    drop = set(cfg.get("drop") or [])

    books = calibre_books()
    changes = {cid: ch for cid, b in sorted(books.items())
               if (ch := plan_book(b, cfg["books"].get(cid), courses.get(cid, []), drop))}
    after = {cid: changes.get(cid, {}).get("tags", sorted(b.get("tags") or [])) for cid, b in books.items()}
    on_shelf = shelves_io({}, False, user)
    add = plan_shelves(cfg["shelves"], after, on_shelf)
    unclassified = sorted(set(books) - set(cfg["books"]))
    missing = sorted(set(cfg["books"]) - set(books))

    for cid, ch in changes.items():
        b = books[cid]
        line = []
        if "tags" in ch:
            old = set(b.get("tags") or [])
            line.append(f"+{sorted(set(ch['tags']) - old)} -{sorted(old - set(ch['tags']))}")
        line += [f"{k}={v!r}" for k, v in ch.items() if k != "tags"]
        print(f"{cid:>4} {b['title'][:44]:<44} " + " ".join(line))
    for name, ids in add.items():
        print(f"shelf {name!r}{'' if name in on_shelf else ' (new)'}: +{ids}")
    if unclassified:
        print(f"unclassified (no entry in config/calibre.yaml): {[(c, books[c]['title'][:40]) for c in unclassified]}")
    if missing:
        print(f"in the config but not in Calibre: {missing}")

    if diff:
        diff.parent.mkdir(parents=True, exist_ok=True)
        diff.write_text(json.dumps({
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "applied": apply,  # noqa: UP017 (3.10)
            "before": {str(c): books[c] for c in sorted(books)},
            "shelves_before": {k: sorted(v) for k, v in sorted(on_shelf.items())},
            "changes": {str(c): ch for c, ch in changes.items()}, "shelves_add": add,
            "unclassified": unclassified}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"plan and snapshot: {diff}")
    if apply:
        for cid, ch in changes.items():
            set_metadata(cid, ch)
        if add:
            shelves_io(add, True, user)
    n = len(changes) + sum(len(v) for v in add.values())
    print(f"{len(changes)} book(s), {sum(len(v) for v in add.values())} shelf placement(s) "
          f"{'written' if apply else 'would change; run with --apply to write'}" if n else "nothing to change")


if __name__ == "__main__":
    main()
