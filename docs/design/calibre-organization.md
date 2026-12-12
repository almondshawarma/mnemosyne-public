# Calibre organization

**Tier 1** (metis D-025). This is a bulk change to the metadata of about 80 books, in a library Aman curates by hand. It can be
undone from a snapshot, and it touches no card.

> Drafted by Claude, not yet reviewed by Aman (he said "you draft and execute", 2026-12-04, while studying for
> finals).

## Need

Aman's Calibre library has grown to 83 books across textbooks, problem books, regulations, exam handbooks,
cookbooks, and a car manual, and it is getting hard to browse. On 2026-12-04 its own tags were a few import
leftovers (three generic "Science"/"Physics" tags, two ISBNs and an archive.org URL as tags, 13 of Chen's chapter
titles). His four shelves held a fraction of what belongs on them (Cookbooks 2 of 12; the course shelves 2 to 3
books each), and ten cookbooks had the author "Unknown".

He needs to find any book in Calibre-Web in two clicks by what it's about, what kind of book it is, or the course
it's for. That organization has to stay true as books are added, without him maintaining it by hand.

## Acceptance check

- **A1 Every book is reachable by kind.** Each of the 83 books has exactly one `kind:` tag
  (textbook, problems, method, reference, regulation, exam-reference, cookbook, manual).
- **A2 Every study book is reachable by subject.** Each book that isn't a cookbook or a manual has at least one
  `subject:` tag. Every subject tag names a domain or branch of `config/topics.yaml`, so books and cards share one
  vocabulary. A branch tag (`subject:physics.em`) always comes with its domain's (`subject:physics`).
- **A3 Course books are reachable by course.** Each books.yaml entry with a `course` carries `course:<CODE>` for
  every course it lists, and the book is on that course's shelf.
- **A4 Shelves are complete.** Every book whose tags match a managed shelf's rule is on that shelf. Nothing is
  removed from a shelf (his own additions stay).
- **A5 The junk is gone, and nothing else of his is.** The tags listed under `drop:` are removed. An ISBN or URL kept in a
  dropped tag survives as an identifier. Every other tag of his, and every `ai:*`/`mnemosyne:*` tag, is unchanged.
- **A6 Authors are right where a book says so.** No author name contains a stray `|`. Author sorts are "Last,
  First" and in the authors' order. A cookbook's author is set only where its own pages name the author.
- **A7 Running it again changes nothing,** and a dry run lists every change before it's made. The run's diff and the snapshot
  of the metadata from before it are kept in `docs/runs/`.
- **A8 The tools still read the books.** After the change, `mnemosyne_books` lists the same keys and a reading of
  one book succeeds (the books tools key on Calibre ids, which don't change).

## Design

- `config/calibre.yaml` holds each book's subjects, kind, series, and author fixes; the shelves and their rules;
  and the tags to drop. `scripts/calibre_org.py` applies it the way `calibre_tags.py` applies the `ai:*` tags: a
  dry run by default, and `--apply` writes through `calibredb` as Calibre's own user. It owns three tag families
  (`subject:`, `kind:`, `course:`), adds and removes only those, and never touches `ai:*` or `mnemosyne:*`.
- **Tags, and no custom columns.** A custom column would change the library's schema. Calibre-Web shows tags as a
  browsable category already, and Calibre desktop nests `subject:physics.em` under `subject:physics` when
  hierarchical tags are on (Preferences → Look & feel → Tag browser).
- **Shelves are rules over tags**, written add-only into Calibre-Web's `app.db` under SQLite's own locking (no
  restart). A new book gets its tags in the config and lands on its shelves on the next run.
- Course tags come from `books.yaml`, so they can't drift apart.

## Alternatives considered

- **Calibre-Web's shelf API** needs a signed-in session, which would mean Claude handling his password, so it's out.
- **Custom columns** (`#course`, `#kind`) are cleaner in Calibre desktop, but they'd change the schema of a library
  he manages, and tags give the same browsing in Calibre-Web.
- **Automatic classification** (by an LLM, or by the books' own subject metadata) misfiles books, since the imported
  subjects are the junk being removed. With 83 books, a reviewed list is cheap and exact.

## Failure modes

- A book added later without a config entry gets no `subject:`/`kind:`, and the dry run says so ("unclassified").
- `calibredb set_metadata --field tags:` replaces all of a book's tags, so the script always writes the full
  merged set (his + `ai:*`/`mnemosyne:*` + its own).
- If Calibre-Web is writing `app.db` at that moment, SQLite's busy timeout waits. If it fails, nothing is half
  written (it's one transaction).
