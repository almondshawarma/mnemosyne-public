---
name: mnemosyne-sources
description: Onboard a book or document into Aman's system so his tools can read, cite, and watch it. That means fetching it from the official source, filing it in Calibre or Paperless with clean metadata, the books.yaml entry, the ai:* and kind/subject/course tags and shelves, a source-watch entry, then deploying and verifying. Use whenever he says he added books to Calibre or documents to Paperless ("I added 3 docs", "get those situated", "put it in Calibre", "pull the NRC rules", "throw them in"), asks for a source to be downloaded and filed, asks what's left to get, or when a handoff names new sources. Not for reading or quoting a book (mnemosyne-books) or carding one (mnemosyne-cards).
---

# mnemosyne-sources

Aman adds sources often: textbooks, standards, regulations, exam specs, course packets. A source is onboarded when:
- it sits in the right store with honest metadata;
- the book tools read it by section;
- it is organized like the rest of the library;
- the source watch will notice a new edition;
- whatever is still missing (paid, behind a login) is on his todo.

This skill is that checklist and its gotchas. The why of each piece is in the files it names; read them, don't
restate them.

**Ground rules:**
- Never buy a standard. Never fetch from a mirror of a paid one. Never create an account for him (MyNCEES, NFPA,
  ASME are his).
- Claude never handles credentials: tokens are used in place on the Obelisk (`obelisk-access` memory).
- A bulk change to his library gets a dry run and a snapshot in `docs/runs/` first.
- Deploying means telling him what changes on the Obelisk.
- Commit only the files you changed. Another session may have work in the other checkout.

## 1. Where it goes

| Calibre (`config/books.yaml`) | Paperless |
|---|---|
| long references read **by section** with an outline: textbooks, handbooks, CFR parts, NASA SE Handbook, NPR 7123.1, ITER PCDH, the Texas Acts and Rules, NUREG handbooks | lecture decks and other courses' materials, short documents (NSPE Code, Reg Guides), dated notices a later version replaces (proposed rules), exam specs |

Paperless versions keep one id and every link when a document is revised: a new edition becomes a new version
(`Paperless.new_version`), never a new document. Non-TAMU documents get no semester tag, so the lecture poller
never cards them.

## 2. Getting the file

- **Free official PDF:** fetch it with a descriptive User-Agent (`mnemosyne-source-watch/1.0 (self-hosted study
  tool)`). Record its URL and SHA-256; they become the watch's baseline.
- **CFR parts:** run `uv run scripts/cfr_pdf.py OUT 10:20 40:261` on the laptop. It renders eCFR with a bookmark per
  §, and `cfr.json` gives each part's name, as-of date, and last amendment (the watch's baseline).
- **NRC documents (Reg Guides, NUREGs):** nrc.gov answers scripts with 403, from both the laptop and the Obelisk,
  and the ADAMS API needs a key. Don't disguise the client. Use the built-in browser:
  - Reg Guides: the Division 1 index (`nrc.gov/regulations-legislation/regulatory-guides-by-division/…`) has pages
    of 20. Each guide's row and the history rows after it carry the revision, its date, and the `ML…` PDF link. The
    first revision row is the current one; a `W` row means withdrawn, and the last issued revision is the one an
    exam supplies.
  - NUREGs missing from the staff index: search `adams-search.nrc.gov` for the number and title.
  - Opening a PDF link shows **him** a save dialog in the Browser pane (the pane can't save silently). Trigger them
    all, tell him to click Save into Downloads, and watch `~/Downloads` for the `ML*.pdf` names.
- **Sites behind a bot check:** iaea.org's publication pages and pubs.aip.org (Cloudflare), pure.mpg.de (Anubis),
  irp.fas.org (a 202 challenge). Never solve or bypass the check.
  - The IAEA's PDFs on `www-pub.iaea.org` fetch fine once you know the link.
  - Otherwise use the built-in browser and his Save click, as for the NRC. That's how the JASON report came in.
  - Look for the same paper on OSTI, arXiv, or the lab's own preprint server (EUROfusion's `scipub`).
- **Springer** (`link.springer.com` PDFs, open access too) needs a cookie jar: fetch the article page first with
  `curl -c jar -b jar`, then the PDF.
- **A web page as a document** (blog posts, Helion's): print it with headless Edge, run from PowerShell, not bash,
  where it prints nothing:
  `msedge --headless --disable-gpu --user-data-dir=<tmp> --print-to-pdf=<out.pdf> <url>`. Join several pages with
  one bookmark each.
- **Chapters released one PDF at a time** (the ITER Engineering Basis Handbook) or a journal special issue (the SPARC
  physics basis): compile one book whose level-1 bookmarks are `Chapter N: title` and whose numbered sections are
  `N.M title`, which is what the section parser reads. When papers would collide on section numbers, make each
  paper a chapter with no inner bookmarks. Keep the compile script with the run, since a new chapter means
  recompiling.
- **Behind a login (MyNCEES) or paid (NFPA 70E, NQA-1, INCOSE):** his to get. Until a PDF exists, mnemosyne is blind
  to the text. Say so on the todo, and watch the edition with a `version` or `reminder` source.

## 3. Paperless

Run a script in the api container on the Obelisk (`docker compose exec -T api python /dev/stdin < x.py`) with
`mnemosyne.ingest.paperless.Paperless`.

- `set_tags(doc, ids, document_type)` **replaces** every tag. Paperless's auto-matching mis-tags new uploads
  (expenses, gas, TAMU…), so always set the exact list.
- `set_fields(doc, title=, correspondent=, created=)`.
- `add_note(doc, text)`: the source URL, the SHA-256 or edition, and anything odd (e.g. "its heading still reads
  'Effective 2021'").
- Look ids up by name: `tag_id`, `document_type_id`, `correspondent_id(name, create=True)`. Type is usually
  Reference; correspondent is the issuing body (NRC, NCEES, NSPE, Texas DSHS…); tags are from his set
  (`engineering`, `nuclear`, a course tag…).

## 4. Calibre

1. **Add it** through `calibredb` in `helios-calibre-web-1`: run as `-u abc` (Calibre's own user), with
   `--with-library /calibre-library`. Set:
   - title;
   - authors (split on `&`), and `author_sort` separately ("Last, First", in the authors' order);
   - publisher, pubdate, series and index;
   - identifiers (`isbn:`, `cfr:10-20`, `ncees:…`);
   - comments (edition, source URL, "not the official edition" where true).

   `--field tags:` and `--field identifiers:` **replace** the whole set.
2. **books.yaml entry:** `name`, `title`, `calibre` id, `edition_note` (the version his copy is), `slug`, `course`,
   `aliases`. Add `text:` only where the status check misjudges the text layer, and say why.
3. **Check readings in the api container** (`books.book_outline`, `books.locate`) with a section ("3.2"), a chapter
   ("ch 4"), and pages ("p 42"):
   - an unnumbered outline means read by page;
   - a section over the page cap means read it in parts;
   - near-empty pages are pictures, and a reading attaches their images by itself.
4. **`ai:*` tags:** on the Obelisk, `python3 scripts/calibre_tags.py` (dry run), then `--apply`.
5. **Organization:** give the book a line in `config/calibre.yaml`: `kind` (one), and `subjects` in topics.yaml's names
   (`physics.em`). Then `python3 scripts/calibre_org.py` (dry run; it lists unclassified books), then `--apply`. Its
   shelves follow the tags, add-only. The design is in `docs/design/calibre-organization.md`.

## 5. The source watch

Add a source to `config/watch.yaml`. The header explains each detector, so pick the cheapest that works:
- `ecfr` (CFR, baseline = the last-amended date);
- `federal-register` (by RIN);
- `file` (SHA-256);
- `link` (a page's matching links);
- `version` (a regex on an edition page);
- `reminder` (paid or behind a login).

Then:
- Link it to the copy it changes: `book:` for Calibre, `paperless:` for Paperless.
- Add the key to the `test_every_t14_source_is_registered` set in `tests/test_watch.py`.
- After deploying, run `POST /sources/run?dry_run=true&only=<key>` with the approve token. It must say `unchanged`; a
  `changed` means the baseline is wrong.

## 6. Deploy and verify

1. Run `uv run pytest -q tests/test_watch.py tests/test_calibre_org.py tests/test_library.py`, `ruff`, and `pyright`
   on whatever you touched in `src/`.
2. Commit and push to main (standing OK). On the Obelisk, `git pull` and `docker compose up -d --build api`:
   books.yaml and watch.yaml are baked into the image.
3. Check `/health`.
4. `GET /books` lists the new key, and `GET /books/<key>/read?where=…` returns the right citation.
5. A second `calibre_tags.py` and `calibre_org.py` run changes nothing.

## 7. Close the loop

- **Todoist:** complete what's done, and add what's left to his source-gathering task (parent `6j782j3GjxHX3vWw`
  in Inbox):
  - each paid or login-only source, with "mnemosyne is blind until a PDF";
  - anything a later session owes (cards, retags, guides).
- **Tell him:**
  - what landed where (ids);
  - what's watched;
  - anything odd you found: a withdrawn guide an exam still lists, a spec whose heading is stale, a document whose
    tables are images;
  - what's still blind.

## Gotchas met so far

- Calibre stores a comma inside an author's name as `|` ("Leo| William R."): set the name "First Last".
- `title_sort` and `author_sort` don't follow a renamed title or authors: set them.
- A CFR part with subparts nests its § bookmarks a level deeper (fixed in `library.outline_kind`).
- 10 CFR 20 Appendix B is GPO's scanned tables in eCFR itself. Half the PDF has no text layer, so `text: clean` with
  a note, and readings of those pages bring images.
- DOE's 10 CFR 835 and EPA's 40 CFR 261 need their own agency as author, not the NRC.
- Paperless titles are capped at 128 characters (`set_fields` answers 400): shorten long official titles; the
  full title goes in the note.
- `calibredb add` prints a page-count traceback and fontconfig noise; the line that matters is `Added book ids: N`.
- On Windows, heredocs eat backslashes: write scripts with the Write tool, then run them.
- `python -I` ignores `PYTHONIOENCODING`: a check script that prints titles needs
  `sys.stdout.reconfigure(encoding="utf-8")` on Windows.
- A long filing run inside the api container dies when another session redeploys the api, because the new
  container has an empty `/tmp`. Write the run to be idempotent (match by exact title), then `docker cp` the folder
  back and rerun it.
- When another session has uncommitted edits in the same config files, stage only your own lines. Write HEAD plus
  your additions as a blob (`git hash-object -w --stdin`), stage it with `git update-index --cacheinfo`, run the tests
  on the staged tree, and leave their edits unstaged.
