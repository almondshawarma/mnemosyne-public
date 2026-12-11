---
name: mnemosyne-guide
description: Write Aman a deep, first-principles guide to any topic, filed in Paperless as an AI document, with an Anki deck mapped to its sections so he reads a section, recalls its cards, and repeats to the end. Pulls the relevant cards from every course (and proposes new ones for the anchors, derivations, and takeaways no card holds yet); updates the guide in place when he asks for changes. Use when he says "help me understand X deeply", "from first principles", "tie X and Y together", "make me a document to read this weekend", "prime me for lecture … and go deeper", "explain it start to finish", "make me a guide", or asks to change a guide he already has.
---

# mnemosyne-guide

A guide is **understanding-shaped**: it takes a topic from its experimental or definitional ground up to where
his courses are, across every course it touches, explicitly enough to read offline with no one to ask. The exam
skill's documents are exam-shaped (the pack, probes, archetypes); a guide has none of that machinery, but it stays
exam-aware. The first was the QM ↔ linear algebra guide (NUEN 201 L09–L17 × MATH 309 L03–L10,
`examples/nuen201-math309-bridge-guide.tex`), which Aman rated the best document he'd been given.

Every guide comes with three things, and isn't done until all three exist:

1. **The document**, written to the [document canon](document-canon.md), filed in Paperless as an AI document.
2. **Its deck**, `~Guide::<Deck>`, with one filtered section per part of the document: the cards that part
   teaches, from any course, plus the new cards written for it. He reads a section, answers its deck, and goes on.
3. **New cards**, only where they earn it: the anchors, key derivations, and takeaways the document teaches that
   no card holds yet. Proposed and held for his review, never written straight to Anki.

Read [document-canon.md](document-canon.md) before writing anything: sources, attribution, teaching, links,
verification, honesty, and the box set. Read `mnemosyne-tutor` (teaching to his memory) and `mnemosyne-books`
(citing his textbooks) too.

**Exam sets are guides too** (Aman, 2026-11-16). The `mnemosyne-exam` skill's documents follow the same canon, go
to Paperless the same way, and get cards the same way, but their sections are the exam's own section decks, so the
manifest says `exam: "~Exam::<COURSE>-<Exam>"` and no `~Guide` decks are built (`mnemosyne-exam` §5f). Use this
skill when the goal is understanding; use the exam skill when a date is coming. Within about two weeks of an exam the
topic overlaps, the guide stays exam-aware (canon §6), and an exam within 7 days keeps its cards from a guide's
decks.

**What makes a good request.** The guide is only as good as what it starts from, so before writing, check you have:
- **the scope in his words**: the topic, the lectures, and how far to climb ("from the photoelectric effect to
  stationary states");
- **the freshest annotated copies** of those lectures (his margin questions become `asked` boxes);
- **the courses to tie together**: a guide's best boxes are connections, so name the second course when he has one
  in mind (QM ↔ MATH 309; 207 ↔ MATH 308);
- **the format** (LaTeX PDF unless he wants HTML), and **when he'll read it** (offline: send the PDF too).

Ask for what's missing in one question, then write.

## 1. Scope

State the topic, the courses and lectures it spans, what it builds up to, and the format. A document he asks for
is **LaTeX → PDF** (`preamble.tex`) unless he asks for HTML (then the exam skill's html-set, with the same boxes).
Pick a short slug (`qm-linalg`) and deck name (`QM-LinAlg`). Sources live in `docs/guides/<slug>/` in this repo:
`guide.tex`, `guide.yaml` (the manifest, step 7), `cards.json`, `checks.py` (sympy), and a `STATUS.md` once there's
anything open. When he asks for changes to a guide he has, start from that folder (`mnemosyne_guides` lists them).

**Where you are decides how it's filed** (step 7): in Claude Code, in this repo, you publish it yourself; in a chat
(claude.ai, the desktop or phone app) you propose it with `mnemosyne_guide_submit` and he files it with one tap.
Everything else is the same.

## 2. Gather (canon §1–2, in his order)

- **Lectures**: `mnemosyne_exam_pack` for each course gives the lectures, their Paperless docs (each with `url`), card
  queries, his margin questions, and the course's `lecturer`; read the decks with `mnemosyne_doc_read` (page images:
  printed text vs his ink). Every page it returns has `url`, the preview at that page: cite with it. Its `lecturer`
  is the name to use (`config/courses.yaml`), whatever the document's correspondent says. Check `recent_documents`
  for a fresher annotated copy.
- **His cards**, every course: `mnemosyne_search_cards` by lecture tag and by topic (`config/topics.yaml`, all the
  disciplines the topic lives in: a guide on QM pulls MATH 309's eigen cards, MATH 308's ODE cards, PHYS 221's
  waves). Note state: reviewed (cite them as building blocks), unseen, weak. Each result carries its `note_id` (what
  a section's `notes` lists) and its `tags`.
- **His questions and mistakes**: `mnemosyne_search_questions` for each of the topic's key terms (every course by
  default; each lecture question has `url`, its slide); `open_mistakes` whose concept appears.
- **Textbooks**: `mnemosyne_book_search` / `mnemosyne_book_read`. Every page and hit has `url` (Calibre-Web at its PDF
  page), and each result the book's `calibre_id` and `edition_note`, which goes in the citation key.
- **Exams within ~2 weeks** that overlap (`mnemosyne_exam_status`): their review sheets, for `\exam` tags.

## 3. Plan the parts

Six-ish parts, each one climb (the example: experiments → vectors → operators → inner products → the lecture
slide by slide → a little further). Each part becomes a deck section, so size it to **10–40 cards** and name it
in a few words that make a good deck name ("Inner products and Hermitian"; no colons or quotes).

## 4. Map the cards (pedagogical judgment)

For each part, choose the existing cards a student who just read it should be able to answer, **from any course**.
Include the building blocks it cites, the results it derives, the anchors it uses, and connected cards from other
disciplines that the part makes sense of. Leave out what the part only mentions in passing (the guide on QM
skipped Thomson's e/m, the Bohr atom's details, least squares, QR). A card goes in one section only: the first
where it's needed. Record the note ids per section in `guide.yaml`. That list is how an existing card joins a
section: never retag notes for it.

The rule both ways: **the document teaches every card its section's deck holds** (in that section or an earlier
one), and **every card the section leans on is in its deck**. After publishing, `scripts/guide.py coverage
docs/guides/<slug>` lists each deck's whole membership, the new cards included, to check it. For an exam set the
decks are cut by lecture tags instead, so coverage is a real check there (`mnemosyne-exam` §5e).

## 5. New cards

Through the card canon (`mnemosyne-cards`), for what the document teaches and no card holds, especially:
- **anchors** worth carrying (an atom-sized box's \(E_1\approx38\) eV);
- **derivations' key moves**, as why-cards (why \(A\sin kx+B\cos kx\) is *every* solution: a 2-dimensional kernel);
- **takeaways and connections** (why observables must be Hermitian; which inequality the uncertainty principle
  rests on);
- **convention traps** the document reconciles, as M-Error cards.

Search first (canon: one idea, one note): a card that exists gets its section, not a twin. Each new card:
- `Source`: `<Deck> guide p. <pdf page>, §<n> <heading>`, and `SourceLink: "{doc}"` (filled in when proposed, so
  the card opens the guide at that page);
- tag `src::guide::<slug>::s<n>`: that's how it joins its section deck once approved;
- course tags bare (`course::nuen201`): a guide isn't a lecture;
- `topic::` and `principle::` tags only from `mnemosyne_topics` (config/topics.yaml): any other is refused (a chat's
  first batch for "Why Light" lost 41 cards that way);
- `checks` the verify gate can read: pint expressions over CODATA names (`deuteron mass`, `elementary_charge`).
  `sqrt(x)` works; write a density as `1e20 / m**3`.

Typical yield is 15–40 for a long guide. Write them in `docs/guides/<slug>/cards.json` (the payload schema); a chat
proposes them with `mnemosyne_propose_cards` instead.

## 6. Write (the canon)

Follow `preamble.tex` and the example. Every part ends with a `recall` box naming its section deck:

```latex
\begin{recall}{QM-LinAlg::4 Inner products and Hermitian}   % prints ~Guide::QM-LinAlg::4 …
Answer this section's cards before reading on. A miss: reread the subsection its Source names.
\end{recall}
```

Up front: how to read it, the box legend, the citation key (with edition notes), the road, the conventions to
settle, the contents. At the end: the dictionary, Check yourself, the exam index if one applies, short reading or
video list (verified links only).

## 7. Verify, build, publish

1. `checks.py` (sympy) for every boxed symbolic result; CODATA for every number.
2. Check the build:
   ```bash
   uv run scripts/check_tex.py docs/guides/<slug>/guide.tex
   ```
   It flattens every `\input` into `guide-flat.tex`, compiles that with `latexmk -pdf` (MiKTeX on the laptop), and
   fails on errors, overfull boxes, undefined references, or a hardcoded `Section~3`. Fix and rerun until it says OK,
   then look at the contact sheets in `build/sheets/` (`--page N` renders one page full size). It copies the PDF to
   `guide.pdf`; publish that, and ship the flat file.
3. Write `guide.yaml`:
   ```yaml
   slug: qm-linalg
   title: "From de Broglie Waves to Stationary States: Quantum Mechanics as Linear Algebra"
   deck: QM-LinAlg
   courses: [NUEN201, MATH309]
   paperless_tags: [physics, math, nuclear, coursework, TAMU]   # existing Paperless tags only
   active_days: 21           # the decks rebuild until then
   recall_below: 0.95        # a seen card rejoins its section once its recall drops below this
   uncap: true               # the default (Aman, 2026-11-15): the parent's limits lifted daily
   sections:
     - {n: 1, name: Experiments, title: The experimental starting point, page: 5, notes: [<note ids>]}
   ```
   `page` is the PDF page the part starts on.
4. Publish, from the repo:
   ```bash
   uv run scripts/guide.py publish docs/guides/<slug> --pdf <the PDF>
   uv run scripts/guide.py cards docs/guides/<slug>
   ```
   `publish` files the PDF in Paperless (type **Guide**, correspondent **Claude**, tags `ai-generated` and
   `mnemosyne-guide`, the course and semester tags, and the manifest's subject tags) and builds the section decks.
   Before uploading it runs the navigation check (`scripts/guide_nav.py check`): every internal link resolves, the
   outline has an entry on every section's page, and a printed contents lists and links every section. It refuses
   a PDF that fails. Fix the PDF; `--skip-nav-check` is for a reason you'd write in the commit, never to get past it.
   `cards` proposes `cards.json`, each card linked to the guide at its page; they wait on the /review page.
5. Commit `docs/guides/<slug>/`.

**From a chat** (claude.ai, the desktop or phone app: no repo, no shell on the Obelisk). Nothing is filed until he
taps File (invariant 7), so steps 4–5 become:

1. Build and check the PDF as well as the sandbox allows (`latexmk -pdf`, then look at the pages), and send it to
   him (`SendUserFile` or the chat's file output).
2. Write it into his connected folder `C:\Helios\Sources\.inbox` with `device_commit_files`, as `<slug>.pdf`.
   Syncthing carries it to the Obelisk within seconds. If that folder isn't connected, say so in one line ("connect
   `C:\Helios\Sources\.inbox` in the desktop app: + → Add folder") and stop at delivery.
3. `mnemosyne_guide_submit(manifest=<guide.yaml as JSON>, pdf="<slug>.pdf", note=<one line: what it is, what it
   asked>)`. It checks the manifest and that every note id exists, and the guide waits on /review with its PDF and
   sections. If it says the file isn't there yet, wait a minute and retry.
4. Propose the new cards with `mnemosyne_propose_cards`: Source `<Deck> guide p. <n>, §…`, `SourceLink: "{doc}"`,
   tag `src::guide::<slug>::s<n>`. His File links every one still waiting to the guide at its page.
5. Tell him: "it's on /review: tap File". After he does, `mnemosyne_guides(slug)` shows each section's cards and
   what still waits for review. **Give him the LaTeX source as a file too**, so a Code session can commit it to
   `docs/guides/<slug>/`. Not optional: without it, every later change can only append PDF parts (§8).

## 8. Updates

When he asks for a change ("add a section on…", "fix the sign in §4"): edit the sources, rebuild, re-verify, and
publish again with `--pdf`. The new copy **replaces** the old one in Paperless: its notes and tags carry over, the
cards linked to it follow to the new copy at the same page (in the Ledger and in Anki), and the old copy goes to
Paperless's trash. Pages that moved: fix the cards' `Source` pages in `cards.json` for cards not yet proposed;
mention moved pages for written ones. A changed `guide.yaml` alone (sections, cards) publishes without `--pdf`.

**A new section's cards:** `uv run scripts/guide.py cards docs/guides/<slug> --section <n>`. Without `--section`,
`cards` sends the whole `cards.json` again, and every card already proposed lands on /review a second time as a
duplicate (the Sig-Detect guide's §7 did, 2026-11-21).

**When the earlier source is missing** (a guide built in a chat whose LaTeX never got committed): don't rewrite
it from the PDF, and never merge PDFs with a page tool. A plain merge silently drops every LaTeX link (they point at
named destinations the merge doesn't carry), the bookmark outline, and leaves the printed contents listing only the
old sections. The Sig-Detect guide shipped three times like that before anyone noticed. Instead:

1. Write the addition as its own part, `docs/guides/<slug>/part<n>.tex` (`\setcounter{page}{…}` and
   `\setcounter{section}{…}` to continue the numbering), built and checked with `check_tex.py` like any guide.
2. List the parts in page order under `assemble:` in `guide.yaml`: the old PDF first (committed, e.g.
   `original.pdf`), then each part's PDF; the contents' area on the old pages; unnumbered back-matter titles.
   `scripts/guide_nav.py`'s docstring has the block.
3. `uv run scripts/guide_nav.py assemble docs/guides/<slug>`. It appends (so no earlier page, and no card's page
   link, moves), restores every link with destinations resolved to pages, rebuilds the outline, re-typesets the
   contents for every section in the old contents' space, links each "Section N.M" mention in the new parts, and
   writes `guide.pdf` only if it passes the navigation check.
4. Publish `guide.pdf`, then `cards --section <n>` for the new part's cards.

`docs/guides/sig-detect/` is the worked example.

## 9. The decks

- A section takes its cards while they're **new, due, or below `recall_below`**. Studying it empties it (each card
  goes home once answered); a rebuild fills it again with what needs another pass. `scripts/guide.py decks` rebuilds
  now; AnkiMobile's Rebuild does the same.
- A card sits in one filtered deck at a time. Guide decks are in CLAUDE.md invariant 9's standing exception
  (Aman, 2026-11-15), and two switches in `config/budget.yaml` under `guides:` turn them on:
  - `release`: walk, focus, and exam decks whose exam is more than 7 days away give up a guide's cards, and are
    rebuilt right after it. An exam within 7 days keeps its cards. When a guide is published or rebuilt on
    demand, only exam decks give up cards; walk and focus decks give theirs up at 04:15, when the governor
    rebuilds them anyway.
  - `daily`: live guides' decks rebuild at 04:15, before the exam decks.
- The parent `~Guide::<Deck>` is a normal deck with its own preset, so every build lifts its limits for the day
  (`uncap`, on for every guide by Aman's standing OK, 2026-11-15): tapping it is the mixed session, a section
  the targeted one. `uncap: false` keeps the preset's limits.
- After `active_days`, the next build removes the sections (their cards go home with their history). The empty
  parent is his to delete on Desktop.

## 10. Close

Tell him: the PDF (also send it with SendUserFile when he's going offline), the Paperless link, the deck and each
section's card count, how many new cards wait on /review (and which dedupe flagged), cards a section couldn't take
because another deck holds them, and anything the canon's honesty markers left open.

Then tell him how to use it, briefly: read a section with a pencil (do each `tryit` before reading on), answer its
deck right away, go on; approve the new cards on /review the same day so they join their sections; ask for changes
in a session ("fix the sign in §4", "add a section on…") and the copy in Paperless is replaced in place.
