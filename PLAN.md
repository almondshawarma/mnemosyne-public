# mnemosyne: the plan

> Fluency as a fallback for first-principles thinking: faster than the tortoise, sturdier than the hare.

I like deriving things, but a derivation stalls every time I have to stop and look up a constant or a sign convention. mnemosyne is how I keep those small pieces close. It's a Helios module, and it turns Anki into a dumb, excellent review surface. Everything else happens on the homelab, my home server: writing the cards, tagging them, aiming them at exams, fixing the ones I keep failing, giving them a voice, and keeping track of how it's all going.

My budget is **about an hour a day, in pieces, mostly on walks**, with an iPhone, AirPods, and a tiny 8BitDo Micro controller.


---

## 0. Principles

1. **Making cards should never be what slows me down.** By default cards are written and approved automatically, and I prune afterwards. Reviewing them first is something I turn on per source.
2. **Each part of a note does one job.** Decks decide *when* I see a card. Tags say *what it's about*. Fields hold *how it's shown or heard*.
3. **Every card asks one thing, with one clear cue, and takes a little effort.** The rules are the canon, in `.claude/skills/mnemosyne-cards/SKILL.md`, and that's the only place they're written down.
4. **A program checks every number.** A number from an LLM is never trusted on its own.
5. **Audio where it's natural** (languages, arithmetic, constants, ear training), and **visual only where it isn't** (graphs, ASL, geometry).
6. **Cards support a derivation and never replace it.** They hold the anchors, the key moves, and the traps. Working a full derivation is its own practice.
7. **Make It Stick, put to work:**
   - retrieval → every card
   - spacing → FSRS
   - interleaving → the mixed walk deck
   - elaboration → the `Elaboration` field
   - generation → language cards in the produce direction, and error cards
   - calibration → error cards, plus speed metrics
   - reflection → the weekly report

## 1. Where it started

The numbers are in `docs/audit-2026-09-23.md`. In short, the collection had plenty of cards. What it lacked was structure:
- decks were used as a taxonomy, and most of them were empty;
- decks, tags, and notes were duplicated;
- there was an overdue backlog, and reviews came in bursts right before exams;
- most notes had MathJax in them, and FSRS-6 was already on.

So the fix was to restructure it, and then build a daily habit around it.

## 2. How the pieces fit

```
 iPad / iPhone ──Share Sheet Shortcut──▶ Paperless-ngx ──(poll tag `mnemosyne`)──┐
 Telegram (helios-agent) ─────────────────────────────────────────────────────────┤
 Claude (claude.ai skill / Claude Code) ──helios-mcp: mnemosyne_propose_cards─────┤
 Obsidian vault (> [!card] callouts, via Syncthing) ──────────────────────────────┤
                                                                                  ▼
                                  ┌───────────────── mnemosyne (homelab) ────────────────┐
                                  │ ingest → extract → propose(LLM) → verify → dedupe    │
                                  │ → speakify → approve policy → write → project        │
                                  │ scheduler: 04:15 daily jobs, 5-min pollers            │
                                  │ state: Ledger tables  | metrics: InfluxDB → Grafana   │
                                  └──────────────┬───────────────────────────────────────┘
                                                 │ internal network only
                                  anki-core (vendored raslab/anki-sync-mcp)
                                  headless collection copy ⇄ self-hosted sync server (helios-anki-sync)
                                                 ⇅
                       AnkiMobile (iPhone: walking) · AnkiMobile (iPad) · Anki Desktop (laptop)
```

**The parts**

| Part | What it is | Notes |
|---|---|---|
| `anki-core` | My fork of `raslab/anki-sync-mcp` | The only thing on the server that writes to Anki. One write at a time, safe to repeat, and it syncs before and after each write. Its destructive, schema, and full-sync switches are off. |
| `mnemosyne` | A Python 3.12 service (FastAPI, with an APScheduler worker) | Ingest, writing cards, checking them, the daily jobs, and an HTTP inbox. |
| helios-mcp tools | `mnemosyne_*` | The cloud instance can only propose, search, and read stats. It never writes directly. |
| helios-agent | Telegram commands | Capture, approvals, exam setup, and the weekly report. |
| Ledger tables | `card_draft`, `card_source`, `course`, `exam`, `ingest_job` | Drafts live here, **not** in Anki. |
| InfluxDB `mnemosyne` bucket | Daily metrics | For a Grafana dashboard. |

**Rules nothing may break.** CLAUDE.md repeats these.
- Each copy of the collection belongs to one process. Desktop, the phone, and anki-core each have their own copy, and the self-hosted sync server on the homelab (`helios-anki-sync`, in use since 2026-08-25) keeps them in step. AnkiWeb isn't used.
- **Note types and templates change only on Anki Desktop,** in a session set aside for it, because a schema change forces a full sync. anki-core never gets the schema switches.
- Every note mnemosyne makes has a `MnemosyneID` (a UUIDv7). Every write is an upsert keyed on it, so running a job twice changes nothing.
- anki-core runs its daily deck jobs only at **04:15** (Anki's day rolls over at 04:00), so it rarely races the phone.

## 3. The collection

### 3.1 Decks and presets

| Deck | Preset | Desired retention | New a day | Most reviews a day | What's in it |
|---|---|---|---|---|---|
| `Now` | Now | 0.90 | governed | 400 | This semester's course cards |
| `Core` | Core | 0.90 | governed | 400 | The fluency core: arithmetic, constants, conversions, Fermi anchors, math results, idioms |
| `Lang::Spanish` | Lang-major | 0.90 | governed | 400 | |
| `Lang::Hindi`, `Lang::French` | Lang-minor | 0.88 | governed | 150 | |
| `Lang::IPA` | Core | 0.90 | governed | | |
| `Reservoir` | Reservoir | 0.85 | 0 | 40 | Past courses, and backlog that can wait |
| `~Walk::Due`, `~Walk::New` | filtered | | | | Rebuilt every day by mnemosyne |
| `~Exam::<id>` | filtered | | | | Only exists in the days before an exam |

"Governed" means the load governor (§5.3) sets the number. When a semester ends, `Now` cards move by a simple rule: `type::fundamental` goes to Core, and everything else to Reservoir. Their tags stay the same.

### 3.2 Note types (frozen in Phase 1)

What every type shares:
- Math is MathJax, `\( \)` and `\[ \]`. Never `$`, and never `[latex]`.
- The IPA font `_CharisSIL.woff2`, and small Noto subsets for CJK, Devanagari, and Arabic, live in media with an `_` prefix.
- Media the pipeline makes is named with the prefix `mn_`.
- Every type has `Source`, `SourceLink`, and `MnemosyneID`.
- The definitions (fields, templates, CSS) are in `desktop/notetypes/`. They're created on Desktop from the debug console with `scripts/anki_apply.py`'s `notetypes()`, which only adds types that are missing. Changing a type that exists is its own deliberate desktop session.
- Every `tts` tag sits inside a `{{#Speak…}}` conditional, so a card with nothing to say plays nothing.

| Type | Fields | Templates | Audio |
|---|---|---|---|
| **M-Basic** | Front, Back, SpeakFront, SpeakBack, AudioFront, AudioBack, Elaboration, Reverse (flag), Source, SourceLink, MnemosyneID | Card 1 · Card 2 (Back → Front; only if `Reverse` isn't empty) | pre-rendered if there is some, else `tts` on Speak* |
| **M-Cloze** | Text, Extra, SpeakText, Source, SourceLink, MnemosyneID | Cloze | `{{tts en_US:cloze:SpeakText}}` on the front, `{{tts en_US:cloze-only:SpeakText}}` on the back; SpeakText uses the same cN numbers |
| **M-Estimate** | Question, Answer, Anchor, SpeakQuestion, SpeakAnswer, Source, SourceLink, MnemosyneID | Card 1 | like M-Basic |
| **M-Error** | Situation, Trap, Fix, Why, SpeakSituation, SpeakFix, Source, SourceLink, MnemosyneID | Card 1: "Situation → what's the trap?" | like M-Basic |
| **M-Lang** | Lang, Target, TargetAudio, Meaning, SpeakMeaning, IPA, Notes, Produce (flag), Read (flag), Source, SourceLink, MnemosyneID | Listen (audio → meaning; only if there's `TargetAudio`) · Produce (meaning → say the target; only if `Produce` isn't empty) · Read (text → meaning; only if `Read` isn't empty) | TargetAudio is pre-rendered; the meaning uses tts |
| **M-IPA** | Symbol, SoundAudio, Description, ExampleWord, ExampleAudio, Source, SourceLink, MnemosyneID | Symbol → sound + description · Sound → symbol | real recordings |
| **M-Ear** | PromptAudio, Answer, SpeakAnswer, Source, SourceLink, MnemosyneID | Card 1 | real audio (generated intervals and chords) |
| **M-Sign** | Video, Gloss, Notes, Source, SourceLink, MnemosyneID | Gloss → sign · Sign → gloss | none; always `mode::visual` |

One rule for walking: the back of a card shows the question's **text** again, but doesn't replay its audio. So audio types don't use `{{FrontSide}}`. Set `speed=` on tts tags, starting at 1.15 for English.

The old `Basic` and `Cloze` notes moved to M-Basic and M-Cloze with Change Note Type, in one desktop session (one full sync). The 171 "Basic (and reversed)" notes became M-Basic:
- 87 kept Card 2, with `Reverse: y`: SI prefixes, polyatomic ions, fractions↔decimals, term↔definition, foreign phrases, and named 2×2 matrices.
- 78 that went from formula to name lost it. That was decided case by case, in `docs/runs/2026-09-23-p1.md`.

Old notes get a MnemosyneID too: a UUIDv7 whose timestamp is the note's creation time, worked out from its nid, so it's the same every time.

### 3.3 Tags

Tags are lowercase kebab-case, nested with `::`.

```
course::nuen201            course::nuen201::l07-quantum-theory-of-light          course::nuen201::u::relativity
topic::physics::em         topic::math::linear-algebra   topic::nuclear::reactor-types
type::fundamental | type::result | type::formula | type::definition | type::trap | type::anchor
src::slides | src::notes | src::chat | src::syllabus | src::homework | src::exam | src::obsidian | src::telegram | src::legacy
gen::ai | gen::human                 mode::audio | mode::visual
lang::es | lang::hi | lang::fr       ipa::place::retroflex  ipa::manner::nasal
status::probation                    (auto-approved AI cards, first 2 reviews)
```

How the old tags were cleaned up:

| Old tag | New tag |
|---|---|
| `Course::CHEM107::Exam2` | `course::chem107::exam2` |
| `Course::CHEM-107` | `course::chem107` |
| `MATH-251` | `course::math251` |
| `PHYS-206` | `course::phys206` |
| `ai-generated` | `gen::ai` |
| `Math::…` and `Science::…` tags that copied the decks | `topic::…` (`Science::` dropped; each piece kebab-cased, `&` → `and`) |
| `Languages::Hindi::Devanagari-Script::X` | `lang::hi::script::x` |
| `Languages::Phonetics::X` | `ipa::place::x` or `ipa::manner::x` (Occlusive → `plosive`); a bare `Languages::Phonetics` was dropped |
| `Languages::Random-Foreign-Phrases`, `Languages::Latin` | `topic::idioms` |
| `type::missed-question` | `type::trap` |
| `type::*` | unchanged |
| *(every note that existed)* | `src::legacy` added |

The rules are in `scripts/retag.py`, and the dry run I reviewed is `docs/runs/2026-09-23-retag.md`.

### 3.4 Moving the collection over (Phase 1, on desktop, in one sitting)

Steps 1 and 2 (back up, re-optimize FSRS, and Check Media) happened in the P0 session.

Everything else was written out first as dry-run diffs, and reviewed:
- `scripts/migrate.py` writes `docs/runs/2026-09-23-p1.{json,md}`.
- `scripts/retag.py` writes the retag diff.

They were applied from Anki Desktop's debug console with `scripts/anki_apply.py`. anki-core didn't exist until P2, and the debug console runs inside Anki's own process, so the collection was never open twice. The order, with the counts to expect, is in `docs/desktop-sessions/2026-09-p1-migration.md`:

1. Create the note types.
2. Set up the presets and decks (`config/decks.yaml`).
3. Delete duplicates, keeping the copy with review history, or else the Aug 2026 copy.
4. Change the note types.
5. Move cards.
6. Retag.
7. Suspend one order of each multiplication pair.
8. Reposition the multiplication facts I kept, easiest first.
9. Fill in fields: MnemosyneID, Reverse, and the speech from `scripts/speakify.py`.
10. Add the `mode::audio` and `mode::visual` tags.
11. Delete the old decks.
12. Full sync, uploaded from desktop on purpose.
13. Check it on AnkiMobile with the controller.

The rule-based speech covers arithmetic, the unit circle, SI prefixes, and polyatomic ions. That made 669 cards `mode::audio`, and 498 of them stay active once the duplicate multiplication facts are suspended.

## 4. Where cards come from

### 4.1 Lectures from the iPad (the main way in; no Canvas token)

Paperless-ngx is the inbox, because it already reads the text, archives, and backs up.

**The "→ Mnemosyne" Shortcut** runs on the iPad and iPhone and takes PDFs and images from the Share Sheet (a GoodNotes or Notability export, Files, Photos). It:
1. Asks for the course from a menu filled by `GET mnemosyne/courses`, with a fixed list in case that fails.
2. Asks for the kind: `slides | notes | syllabus | review-sheet | graded-homework | graded-exam`.
3. Asks for the lecture or assignment number.
4. Sends it to Paperless (`/api/documents/post_document/`) over Tailscale, with:
   - the title `NUEN201 | L07 | slides`
   - the tag `mnemosyne`
5. Shows a notification.

If the Shortcut isn't handy, files dropped into `consume/mnemosyne/<COURSE>/` work too, with `PAPERLESS_CONSUMER_SUBDIRS_AS_TAGS`, and the lecture number comes from the filename.

**What Paperless already knows (checked 2026-09-24).** Every lecture from Fall-26 was already filed with:
- a `document_type` of `Lecture`, `Assignment`, `Exam`, or `Syllabus`;
- a course tag (`NUEN-201`) and the semester tag (`Fall-26`);
- a title like `NUEN 201 L05 - Lorentz Transformation and Relativistic Energy`.

That's enough, so the worker reads it as is. The `COURSE | L07 | kind` titles are only needed for files the Shortcut adds. `config/courses.yaml` maps course tags to course codes.

About 22 lectures and every syllabus were waiting when this was written, to be carded once P3 landed. On 2026-09-24 I decided against a stopgap way in, and kept the phases in order. *Update 2026-09-26:* once P3 was live, Claude carded the backlog lectures for the first exams in a session, and I reviewed the cards it held. The syllabi became exam maps, and new uploads go through the pipeline.

**Two things worth more than the model's own reading of the slides:**
- **Emphasis:** what the professor stressed or called exam material, and what confused me. It goes in a Paperless *note* on the document, or as stars and highlights in the GoodNotes export. The worker hands notes and annotations to the model as the first things to card.
- **Graded work:** a returned exam (`document_type: Exam`) comes in by default, like a lecture. An `Assignment` needs the `graded` tag, since a blank one is only context. Each gets a debrief (§4.6).

**What comes in** (decided 2026-09-24, so tokens aren't spent on documents that don't matter):
- **Lectures come in by default,** from P3's start onward. Tagging one `mnemosyne-skip` leaves it out.
- **Everything else needs the `mnemosyne` tag.** That includes graded work, readings, and review sheets, and also lectures filed before P3 started.

**The worker:**
- Every 5 minutes, it looks in Paperless for this semester's documents (`paperless_semester_tag`) in a course it knows, that come in by the rules above, and that don't carry `mnemosyne-done` or `mnemosyne-error` yet.
- Before writing cards, it finds the cards that already carry the same lecture's tag (`course::X::lNN*`) and passes them in. Sending a lecture again then adds to its cards or sharpens them, and doesn't duplicate them.
- It downloads the **original** file through the Paperless API, with a token from Docker secrets. The laptop keeps no copies.
- It sends Claude the PDF itself, text and page images. Paperless's OCR text is only a fallback, because Tesseract is weak on handwriting.
- It tags the document `mnemosyne-done` or `mnemosyne-error`.

**My marks and my questions** (2026-09-29):
- **How I mark slides:** `config/annotations.yaml` writes down habits I already had. A red ★ or "card idea" means it must become a card, and a handwritten question is a question.
- **Must-card:** every one becomes a card, or a `skipped` entry that says why.
- **Questions:** each handwritten question comes back in the payload's `questions`, with a short answer, a sharper version of it, a kind, and sometimes a card.
  - They're kept in the Ledger (`question`), shown on the review page's Questions tab, and copied into the lecture's own Paperless stub in `Sources/Paperless/`, in a block below the ingester's marker. I tick them off there, and the stub links the day and the course. (From 2026-09-29 to 10-04 each lecture had its own questions note. I retired it so the vault doesn't grow a second file per lecture.)
  - Questions that reach past the course go to Hyperion, two at most per lecture.
  - The Sunday report counts them by kind, so I can see whether they're shifting from clarifying toward why, what-if, and connection.
  - The tutor offers the ones still open.
- **Catching up:** `POST /questions/extract/{doc}` reads a filed lecture for its questions only.

**Decks sent again** (2026-10-04):
- **Fingerprints:** the pages of every carded lecture PDF are fingerprinted (`deck_page`), with a hash of each page's printed text and a small grayscale picture that shows new handwriting.
- **When it's the same deck:** an upload is a copy of an earlier one when they share at least half the slides of the smaller one (and at least 3). The lecture number it was sent under doesn't matter. Handwritten notes have no text layer, so they match by lecture number. Slides never match notes.
- **Replacing the old copy:** the new copy replaces it in Paperless. Notes and tags carry over, and the old copy goes to the trash. The title covers both lectures (`PHYS 207 L07-L08 - Capacitors`).
  - The old copy's cards get the new SourceLink, patched field by field in Anki.
  - Its questions, and their vault note, move too.
- **Carding only what changed:** a page is carded only if no carded copy in the course has the same slide unmarked. A recap slide a professor carries into the next lecture is skipped unless I write on it. New cards get the tag of the lecture the copy was sent for.
- **A file identical to the byte** adds nothing. Its title just gains the new lecture number.

**Readings** (2026-10-04): sections of textbooks from `config/books.yaml`.
- **Which part:** a section from the book's PDF outline (`2.3`), a chapter (`ch 2`), or pages (`p 39-47`), up to 45 pages at a time.
- **From the ebook:** the Calibre library is mounted read-only. The review page's **Read** tab picks a book and section (or `POST /readings`), and those pages are carded.
- **From my own copy:** I scan the pages into Paperless and give them the `mnemosyne` tag, now or whenever I want them carded.
  - With a title like "Chen 2.3", the poller cards it within 5 minutes. Otherwise it waits on the Read tab, which asks for the book and section and retitles the scan.
  - My marks on the scan come first (canon 16). When the book is in Calibre, the ebook's text for that section comes along as a clean reference.
  - Handwritten questions are kept, like a lecture's.
- **Cards:** tagged `src::book::<slug>::<where>` (for example `src::book::chen::s2-3`). A book I'm reading on my own goes to `Core` with no course tag. A course textbook (`course:` in books.yaml) goes to `Now` with a plain `course::<code>`.
  - Readings are always held for review (`approval.yaml`).
  - A section is carded once (ingest_job kind `reading`) unless I ask again.
- **Outlines of every shape** (2026-10-06): chapters may be numbered, unnumbered above a numbered first section (Griffiths E&M), "Lecture N" (Susskind), or numbered like the part heading beside them (Griffiths QM). books.yaml fixes what a PDF gets wrong: `offset` (no page labels), `outline_shift` (bookmarks one page early), `number_sections` (sections without numbers, as in University Physics), `last_page` (something else merged after the book), and `text` (a text layer judged wrong).
- **A book several courses share** maps chapters to courses (`course: {PHYS207: [21-32], PHYS221: [17-20, 33-36]}`). A reading belongs to its chapter's course, and chapters no course covers are self-study.

**Research papers** (2026-10-06): `src/mnemosyne/papers.py`.
- **How they come in:** a Paperless document of type Paper with the `mnemosyne` tag (the Shortcut's `paper` kind, with a course or without). The poller cards it within 5 minutes, and `POST /papers/{doc_id}` does it right away (`again` redoes it).
- **Cards:** the canon's "Research papers" section. Claims are attributed and dated (`type::claim`). The core gets carded: the question, the key idea, the headline result with its uncertainty, what it beats, a trick worth reusing, and the caveat. Numbers are as the paper reports them, and never checked against anchors. They're tagged `src::paper::<slug>` (the slug comes from the Paperless title, plus the year). A paper I'm reading on my own goes to `Core`, and one with a course tag to `Now` with a plain `course::<code>`. Always held (`approval.yaml`).
- **Copies:** page fingerprints are kept under `paper:<slug>`, so a copy filed again under the same title is carded only where it's new or newly marked.
- **What it assumes:** the model lists what the paper expects me to know. Each item is checked against my cards (`learner.search`), and when it's missing or weak, against my books (the books index). They're kept in the `paper` table (migration 0013), shown as "Before you read" in the paper's stub, and listed in the learner profile's `papers`.
- **Theses** count as books: Calibre and `config/books.yaml`.

**Books for the tutor** (2026-10-06): `src/mnemosyne/library.py`, read-only.
- **What each book is like:** each PDF is judged from a sample of pages. Is it born digital or scanned? Is its text `clean`, `math-garbled` (the math glyphs are lost, as with TeX fonts and Mathematica exports), `ocr`, or `none`? And what does its outline offer? Every result says so, and Calibre carries it as `ai:*` tags (`scripts/calibre_tags.py`, a dry run unless told otherwise, and it only touches its own tags).
- **Tools:** `/books` (the list, or one book's outline), `/books/search` (full text, with SQLite FTS5 in a cache volume, warmed at startup), `/books/{key}/read` (the printed text and page numbers, a citation, and page images when the text can't carry the math), and `/books/{key}/problems` (each book's problem style, its difficulty marks, and University Physics' Section groupings). The MCP tools are `mnemosyne_books`, `mnemosyne_book_search`, `mnemosyne_book_read`, and `mnemosyne_book_problems`, on every instance.
- **How they're used:** the `mnemosyne-books` skill. It cites every use, quotes briefly, takes math from page images unless the text is clean, and gives practice problems one at a time in review sessions. The tutor links to it.

### 4.2 From Claude, in a conversation

`.claude/skills/mnemosyne-cards/` is both where the pipeline's prompt comes from and a skill I can upload to claude.ai.
- **In the middle of a conversation** ("mnemosyne this", "distill into cards"), the skill applies the canon.
  - If the `mnemosyne_propose_cards` tool is connected (helios-mcp over the tailnet, as in Claude Code), it calls it. Opening it up to claude.ai waits on a security review (decided 2026-09-25).
  - If not, it writes a fenced `mnemosyne-cards` JSON block, which I can forward to Telegram or paste into `POST /inbox`.
- **On the iPad:** I attach the lecture PDF in the Claude app and say "mnemosyne this". The cards are the same as §4.1's, and I can talk about them too.

### 4.3 Telegram

| Command | What it does |
|---|---|
| `/card <text or photo or voice>` | Drafts cards; voice goes through Whisper first |
| `/es <sentence>` | Spanish sentence mining → M-Lang |
| `/hi <sentence>` | Hindi sentence mining → M-Lang |
| `/fr <sentence>` | French sentence mining → M-Lang |
| `/exam` | How the exams look |
| `/due` | How many cards are due |
| `/report` | The weekly report, now |

Batches to approve come with buttons: **Approve all · Review · Reject**.

### 4.4 Obsidian

- **Watcher:** a `> [!card]` callout anywhere in the vault becomes a draft. It's keyed by a hash of its content, so editing it updates the card and doesn't make a second one.
- **Privacy:** the `ai:` tiers in a note's frontmatter are respected, and an `ai: none` note is never read.
- **Writing back (nightly, one way):**
  - `Sources/Lectures/<COURSE>/<COURSE>-L07.md` gets a summary, the list of cards with how well I remember each, and the Paperless link.
  - Source notes get a `<!-- mnemosyne:start -->…<!-- mnemosyne:end -->` block with the card count, the mean R, and leeches.
  - Nothing outside the markers is ever touched.

### 4.5 Syllabus → exam map

**Exam dates come from the calendar.** The Helios Ledger's `calendar_event` table already holds every midterm, in the **Exams/Assignments** calendar, with titles like `PHYS-207-210 Exam II`. The same event shows up once per Google account, so rows are deduplicated by title plus start time. Finals weren't on the calendar yet when this was written.

A syllabus (`kind=syllabus`) goes to the LLM only for what the calendar can't give: which lectures each exam covers, by unit. The `exam` rows that come out are confirmed on Telegram. Lecture cards get `course::X::u::<unit>` tags from this map.

**Quizzes and changes come in by themselves.** Helios's calendar ingester already pulls my Canvas calendar feed into the Ledger, and quizzes show up there when instructors post them, usually no more than a week ahead. The 04:15 job reads `calendar_event` again every day and upserts `exam` rows:
- `kind: exam | quiz`;
- a new or moved event re-plans its deck that same night;
- a quiz covers the lectures since the last assessment unless told otherwise, and gets a shorter window (T−5).


### 4.6 Graded work → error cards

Built 2026-10-06 (`graded.py`).

**One way in.** Every return becomes a PDF in Paperless, wherever it came from. There's no Canvas or Gradescope integration (no Canvas token, and Gradescope has no API).
- **On paper, with the answer key:** I mark it myself, and my red ink is the diagnosis. How I mark is in `config/annotations.yaml` (`graded`).
- **Gradescope:** "Download Graded Copy". The rubric items that were applied are there even when the professor wrote no comments.
- **Canvas:** the submission with its rubric, saved or screenshotted.
- **My one line per miss** (red ink, or a Paperless note for returns online) matters most when nobody else wrote anything.

**The debrief** uses the `graded` route, the strongest model on the gateway (Opus 5), with pages at 150 dpi because the grading is handwritten. For every question that lost points, the model:
1. solves it again, and says whether it agrees with the key;
2. finds the wrong move, quoting what I or the grader wrote;
3. sorts the miss: conceptual | fact | procedure | careless | time | misread;
4. gives the trap, the fix, and the why, with the lecture and topic.

**Cards:** a conceptual miss gets an M-Error card and a fact miss gets an M-Basic card, and both are always held for review. The other kinds are only logged, since a card can't fix carelessness. Patterns across exams show up instead.

**What confirms a diagnosis:** only something written down, like my note, a grader's comment, or a rubric item. If a diagnosis comes from the key alone, or the model's own solution disagrees with the key, the card says so, and I see the doubt on the review page. Approving the card confirms it.

**Where it all goes:**
- **Ledger:** `graded_work` holds the score, the matching exam on the calendar, and how ready the exam deck said I was the day before (to calibrate it). `mistake` holds each miss.
- **Learner profile:** `graded` has the results, the open mistakes, and the pattern by kind. Before the next exam, the tutor drills fresh versions of each open mistake (tutor skill §3a). *Since 2026-10-07* it logs every try through `mnemosyne_log_attempt` (`POST /mistakes/{id}/attempts`, with the propose token) into `mistake_attempt`: right or wrong, and whether it took a hint. The profile and the stub say "tried, clean", so "never tried" looks different from "tried and still falling for it". A try never closes a mistake. Only my tick does.
- **Stub:** the exam's Paperless stub gets the debrief, with each miss as a task. Ticking one marks it fixed.
- **API:** `GET /graded`; `POST /graded/{doc}` (`?again=true` after adding a note); `POST /mistakes/{id}/decision` (confirm, wrong + what happened, fixed, reopen).

### 4.6a Exam prep material (2026-10-07, `prep.py`)

The last piece of P3. Review sheets, practice exams, and keys were failing as lectures with no lecture number (#455).

- **What counts:** a Lecture- or Exam-type document whose title says review, practice, mock, sample, key, solutions, or answers, and that has no lecture number (`MATH 309 Exam 1 Review`). I only file what I've worked or marked. An untouched one goes to a session instead.
- **Which exam it's for:** the one its title numbers (`Exam 1 Review` → Exam I), or else the next exam after it was filed.
- **What happens:** the model (route `prep`) reads it once. It returns the scope, format, and rules it states, the professor's emphasis and my marks, and every problem, each with its lectures, its topics, and what I did on it. That goes into `exam_material`. **Nothing is carded.** Cards come from what I understand after working it. A marked practice exam (Exam type, tagged `graded`) also gets a debrief, like graded work.
- **The exam pack** (`GET /exams/pack`, `mnemosyne_exam_pack`) is where the `mnemosyne-exam` skill starts. It has:
  - the exam, and the course's exam rules (`config/courses.yaml` `exam:`: my own sheet, one provided, or unknown);
  - each lecture's Paperless documents and card counts (strong ones are candidates to build on, and weak ones are gaps);
  - the prep material, each problem with the cards that cover it right now (`uncovered` means no card anywhere);
  - my open mistakes and probes.
- **Documents:** `GET /documents/{id}/read` (`mnemosyne_doc_read`) gives 12 pages a call, as text with page images. Only course documents can be read (lecture, exam, assignment, or syllabus types with a course tag). Nothing else in Paperless can be read with the propose token.
- **Probes** (`probe`, `POST /probes`, `mnemosyne_log_probe`): before writing anything, the skill asks me a question one step past a card I hold. If I get it, the card is something to build on, and the cram sheet starts from it. If I miss it, it's a card I can recall but can't use yet. The learner profile carries the recent misses. Probes only add.
- **The skill** writes a cram sheet (HTML with a quiz mode, published as a private Artifact), worked solutions (a LaTeX PDF), and, when the course lets me bring my own, a formula sheet that spends its space on the gaps. All three follow my Exam I sheets (`.claude/skills/mnemosyne-exam/examples/`).
- `POST /prep/{doc}` runs one now (`?again=true` to read it again).

### 4.7 The pipeline, step by step

1. **extract:** document → pages and text, plus metadata from the title.
2. **propose:** an LLM call with the canon and the source, which returns cards as JSON (the schema is in SKILL.md).
3. **verify:**
   - a `pint` check of the dimensions of every quantity;
   - a check of the value against `scipy.constants`, or against `data/anchors.yaml`, a list I keep for nuclear data (from NNDC). Any mismatch rejects the card;
   - a check that the note type and fields fit the schema.
4. **dedupe:** how close each card is to the notes I have, by embedding (nomic-embed-text through Ollama, cosine similarity). At 0.92 or more it's a duplicate, and from 0.88 to 0.92 it's flagged for review. Inside one batch only 0.97 or more counts, since related cards on one idea are on purpose. I tuned it on 2026-09-25 from 0.85, which flagged cards that only shared a topic. A duplicate of a note already in Anki isn't simply dropped: that note gains the new card's `course::` tags. Then one note serves every course that teaches the idea, and lands in each one's exam deck (decided 2026-09-26).
5. **speakify:**
   - rules for arithmetic;
   - MathJax (in Node) turns TeX into MathML, and the **Speech Rule Engine** (ClearSpeak) reads formulas;
   - an LLM handles prose mixed with math;
   - anything whose meaning depends on a picture gets `mode::visual`.
6. **approve:** by the policy in §4.8.
7. **write:** an upsert through anki-core by MnemosyneID, then a sync.
8. **project:** Obsidian and metrics.

Which model does what:
- School material (slides, homework): my university's AI gateway. The first plan was to fall back to the direct Anthropic API when the daily cap ran out; §11 has what happened instead.
- Chat and Telegram: the direct API.
- Tagging and sorting: local qwen is fine.
- Model names live in config, never in code.

### 4.8 What gets approved how

`config/approval.yaml`:
- `slides`, `notes`, `chat`, `obsidian`, `telegram`, and `legacy` are **approved automatically**, with `status::probation`.
- `graded-*`, `syllabus`, and any card whose check failed or was skipped wait for **me to review** in Telegram.

**Calibration** (decided 2026-09-24): for the first lecture of each course, every card goes to me. The ones I approve join the skill's golden set, which is the test for any change to the prompt. After that, slides are approved automatically, on probation as above.

**The review page** (added 2026-09-25): any batch Claude writes in a session can go to the [review page](https://claude.ai/artifact/LqGHzXP3LPXrwCPTW3HSP7) when I ask. Batches, payloads, and decisions lived in the artifact's database, and Claude read the decisions back with local tools, so approving stayed mine (invariant 7). Approved batches waited in `drafts/` until P2 could import them into `card_draft`. The steps are in `.claude/skills/mnemosyne-cards/review.md`. *Update 2026-09-25:* the page moved into mnemosyne itself, as `/review` on the tailnet (`review_set` and `review_item` in the Ledger). New cards wait as drafts until I decide them, an approval writes straight to Anki, and the artifact is retired. Each decision keeps its reason (`card_draft.decision_note`, `before_json`; `GET /review/decisions`), and Claude reads them to propose changes to the canon. On a review set, a likely duplicate is held with a flag and not dropped, since I see every card.

A card on probation that I mark with `*` in its first two reviews goes straight to the leech doctor. Each source's approval rate is tracked, and when one falls below 85%, that source switches to review until the prompt is fixed.

## 5. Scheduling

### 5.1 What comes first

The order is exam windows, then Now, Lang::Spanish, Core, the minor languages, and Reservoir. Anki can't express an order like this directly, so it's built from:
- review caps on each preset,
- the governed new-card limits,
- the order the walk deck searches in.

### 5.2 Exams

Starting 10 days before each exam, mnemosyne builds or refreshes `~Exam::<COURSE>-<Title>` (for example `~Exam::PHYS207-Exam-I`) every day at 04:15. That happens right after the day's card write, and before the walk decks, because a card can sit in only one filtered deck at a time. `schedule/exam_decks.py` does it.

- **Which exams:** ones whose map I confirmed on the review page with at least one lecture. An exam inside its window with no lectures is reported as unmapped.
- **The search** (decided 2026-09-26): `(tag:course::<c>::lNN* OR …) -is:suspended (is:new OR prop:r<θ)`. It works lecture by lecture, because that's how cards are tagged and exams are mapped. Cards I haven't seen come in, so I see them. Cards I have seen stay only while my recall of them is below θ. This replaced the first plan, unit tags plus repositioning unseen cards, which could never bring a card up while new cards a day was 0.
- **The threshold:** θ climbs in a straight line from 0.85 at T−10 to 0.95 at T−1, and stays at 0.95 on exam day.
- **Finals** (2026-11-13): `exam_window.finals_days_before` gives exams titled "Final" their own, longer window (30 days),
  and θ climbs over it. When a final shares lectures with a midterm that's also open, the final's deck is emptied
  first and rebuilt after the midterm's, so the nearer exam gets the shared cards.
- **Order:** retrievability ascending. Relative overdueness fails on tag searches in Anki 26.09.3.
- **Rescheduling:** "Reschedule cards based on my answers" is **on**. FSRS handles early reviews well, so nothing needs undoing afterwards.

The day after the exam, its deck is removed, and its cards go home with their history. `POST /exams/decks` runs the same job whenever I ask.

*How it got here:* on 2026-09-26 I built the first exams' decks by hand ([`docs/desktop-sessions/2026-09-p3-exam-decks.md`](docs/desktop-sessions/2026-09-p3-exam-decks.md)), and P4 took them over by name.
- anki-core gained filtered-deck tools (`services/anki-core/PATCHES.md`, patch 3).
- It now gives mnemosyne the admin scope, fenced in by the client's allowlist (CLAUDE.md invariant 9, the standing exception).

### 5.3 The load governor

`schedule/governor.py` runs at 04:15 after the exam decks (live since 2026-09-26). It decides how many new cards I get each day, so the reviews they bring stay inside my time budget.
- **How it applies them** (decided 2026-09-26): it sets each deck's **today-only** new limit through anki-core. That limit runs out by itself tomorrow, so a missed morning means no new cards, and never too many. The presets keep new cards a day at 0 and never change (CLAUDE.md invariant 9, the standing exception).
- **The budget:** `walk_minutes` and `desk_minutes` in `config/budget.yaml`. The usual split is 40 + 15. That leaves about 20 minutes of the walking hour for listening to Spanish, which isn't Anki.
- **Measuring each night:** the mean seconds per review over the last 14 full days, for the whole collection (filtered decks make timing per deck unreliable). Under 50 timed reviews, it uses `governor.seconds_per_review`. Each day's minutes go into the Ledger (`load_day`), and `GET /schedule` checks them against the budget, ±15%.
- **Looking ahead:** the mean daily review load over the next 7 days, from what's already scheduled, with overdue cards counted on day 0. New cards are priced with a simple model: one new card a day, kept up, costs `governor.new_card_reviews` (5) answers a day. FSRS's own simulation can come later, if the ±15% check fails.
- **How many:** new cards today = (budget − the load ahead) ÷ the cost of a new card, kept between 0 and `governor.max_new_per_day` (25).
- **Sharing them out:** new cards are split across decks by weight, only among decks that have new cards outside the exam decks. A deck with none (no Spanish deck yet, say) passes its share on. Each deck's share is split between `~Walk::New` and the desk by how many of its cards have audio, so cards that only work at the desk aren't starved during a long audio run like the multiplication facts. The desk part is its today-only limit:

| Deck | Weight |
|---|---|
| Spanish | 0.45 |
| Now | 0.30 |
| Core | 0.15 |
| Hindi | 0.05 |
| French | 0.05 |
| IPA | |
| ASL (from 2026-10-05) | 0.05 |


IPA had no weight until 2026-10-07, so its cards never came in. A deck needs a weight to be governed at all, because the presets keep new cards at 0. IPA's share is a desk limit: `Lang::IPA` isn't one of the walk homes, and its cards reach walks once they're due.

During the one-time backlog clear (§5.5, through 2026-10-04), Core, Now, Hindi, and French got nothing, and `~Walk::New` kept bringing in the multiplication facts, 10 a day (`backlog_clear.walk_new`).

### 5.3a Focus decks (2026-10-05)

A subject I want to practice on purpose gets `~Focus::<Name>::New` and `::Due`, from `focus:` in `budget.yaml`. They're rebuilt at 04:15, after the exam decks and before the walk decks.
- **New:** `new_per_day` new cards on the subject, taken out of the governor's total for the day.
- **Due:** the subject's cards that are due, or whose recall is below `recall_below`, weakest first.

The first focus is Plasma (`topic::plasma`, Chen, and fusion cards). When a focus comes out of the config, its decks are removed the next morning.

### 5.4 Walk decks

| Filtered deck | Search | Limit |
|---|---|---|
| `~Walk::Due` | `tag:mode::audio is:due -is:suspended`, retrievability ascending | 400 |
| `~Walk::New` | `tag:mode::audio is:new -is:suspended (note:M-Lang OR note:M-IPA OR deck:Core)`, in due order | today's governed count of new walk cards; the deck is removed on a day with none |

`schedule/walk.py` rebuilds both at 04:15 (live since 2026-09-26). `~Walk::New` goes first, so yesterday's half-learned cards go home before `~Walk::Due` looks for due ones. Exam decks build before either. A rebuild never takes a card that's already in another filtered deck, so there's no need for `-deck:~Exam*`.

### 5.5 The backlog I started with (the first two weeks)

- Overdue cards stay in the decks they belong to, and get cleared on walks at about 35 a day. I expected about 40% Again, and FSRS relearns them fine.
- Cards stuck in learning get the same treatment.
- The CHEM107 material goes to Reservoir at a retention of 0.85, with a cap of 40 a day.
- The new multiplication facts come in at 10 a day, **by audio**, since they're ideal for walking.

## 6. Walking

- **Hardware:** an 8BitDo Micro in Keyboard mode, remapped in the 8BitDo Ultimate Software app (mobile). AnkiMobile ignores small 8BitDos in gamepad mode, but it accepts keyboard input.

I hold it with A pointing up, and my ring and pointer fingers on L and R. The final map was set in the 8BitDo Ultimate Software app, and every key was confirmed working in AnkiMobile on 2026-09-24:

| Button | Key (8BitDo app) | Action |
|---|---|---|
| A | `1` | Again |
| B | `2` | Hard |
| Y | `3` | Good |
| X | `4` | Easy |
| + | `Space` | show the answer |
| − | `Win+Z` (⌘Z on iOS) | undo the last answer |
| R | `R` | replay |
| D-pad ↑, ↓ | `R` | replay |
| D-pad ← | `-` | bury |
| D-pad → | `Shift+8` (`*`) | mark → leech doctor |
| L, L2, R2, Star, Heart | Null | unmapped (they sit next to resting fingers, or the controller uses them) |

- **Grading:** all four buttons. Hard counts as a pass in FSRS, so anything I didn't actually recall is Again.
- **AnkiMobile settings:** Auto Advance off, so I set the pace with `+` and the grade buttons. Autoplay on. A deck-list widget or a Shortcut starts it with one tap.
- **In a pocket:** try Guided Access with touch disabled, plus keyboard input. If that doesn't work, use minimum brightness and a pocket facing my body.
- **Where the audio comes from:**
  - Phase 1: iOS voices through `{{tts}}`. No media at all, and it works offline.
  - Phase 5: neural TTS rendered ahead of time for each card (`AudioFront`/`AudioBack`), so it sounds the same everywhere and works offline. A local model on the homelab's GPU while that exists, or else cloud neural voices.
- **What walking is for:** languages (where listening is the skill I'm training), arithmetic facts, constants and anchors, IPA sounds, ear training, and definitions. Graphs, geometry, long formulas, and ASL are for the desk.

## 7. Languages

- **Spanish:**
  - One variety: es-MX, the natural default where I live.
  - Sentences first. A frequency-ordered set of sentences from Tatoeba (keeping the attribution field), plus sentences I mine with `/es` and from podcasts and shows.
  - Every note gets a Listen card, and Produce is on for the most frequent items. Cloze is only for grammar points.
  - 10–15 new a day to start, and the governor tunes it.
- **Hindi:**
  - The script is mostly done. Next is the most frequent vocabulary plus short sentences, with Devanagari, IPA, and audio, at 3–5 a day.
  - The consonant cards I have become M-IPA-style, with the sound's audio.
- **French**: standard metropolitan French.
  - **Sound first**: the rules from spelling to sound (silent endings, liaison, *oi* /wa/, the nasal vowels) and
    minimal pairs: tu/tout, dessus/dessous, vin/vent/vont.
  - **Then vocabulary:** the most frequent ~500 words, travel phrases. Sentence mining with `/fr` once it's live.
  - Anki is one part. The free audio course *Language Transfer: Complete French* runs on walks, then RFI's
    *Journal en français facile*, and one conversation a week.
  - **Audio** (2026-10-31): every French card's Target is read aloud by Piper, a local neural voice running on the api's CPU
    (`config/speech.yaml`, `speak/tts.py`; free, and about 0.05 s a phrase). It's rendered into `TargetAudio` when the
    card is first written, and the review page plays it before I approve. That turns on the Listen card. `Lang::French` is a walk home, so audio cards come in on walks, and Read cards stay at the desk.
- **IPA** (built 2026-10-05): 93 M-IPA notes, covering the pulmonic consonants, the 28 vowels, the common affricates, w, ʍ, and dark l (`data/ipa.yaml`).
  - **French's sounds** (added 2026-10-31): the nasal vowels ɑ̃ ɔ̃ ɛ̃ œ̃ (Peter Roach's recordings; œ̃ is the word
    *un*) and ɥ (Lingua Libre), with `ipa::nasality::nasalized` on the vowels. That makes 98 sounds.
  - Each sound is the Wikimedia Commons recording from its Wikipedia article, or a file I pinned where the article's was wrong. `scripts/ipa_audio.py` fetched them, converted them to mp3, and committed them to `data/audio/ipa/`.
  - The author and license go in the Source field.
  - Tags: place, manner, and voicing (or height, backness, and rounding).
  - Example words come from English, Spanish, Hindi, and French first, and those sounds come first on walks too.
  - The writer attaches each recording (`mnemosyne/audio.py`).
  - Audio for the example words waits for P5's TTS.
  - **Reviewed 2026-10-07:** all 93 approved and written with their recordings. My note asked for both directions, to practice transcription. Each sound already has both (symbol → sound, and sound → symbol). Transcribing whole words (hear a word, write its IPA) would need a new M-Lang template, which is a Desktop change, so it waits until words have audio.
  - **Later, the sounds' features** (my idea, 2026-10-29), the same idea as ASL's form below:
    - **Features:** PanPhon's articulatory feature vectors and PHOIBLE's inventories give each sound its features. Then neighbours can find sounds that are easy to confuse (ɾ/r, dental/retroflex) by their distance in feature space, and not by the glyph, which embedding models squash together (every IPA glyph scored 1.00 against घ).
    - **Pronunciation:** later, a phoneme recognizer listening to my own recordings could check how I say them.
    - **Data:** giving recordings or transcriptions to open sets (Wikimedia Commons, Tatoeba audio) is an easy way to give back.
- **IPA on every language card** (canon 23, my call, 2026-10-07):
  - A broad transcription in slashes in each M-Lang card's `IPA`, in one standard per language.
  - The native script stays on the front, for reading.
  - Minimal pairs for the contrasts English merges: Spanish ɾ/r, Hindi dental/retroflex and plain/aspirated, French y/u.
  - Listen cards need audio: real recordings, or P5's TTS.
- **Arabic and Mandarin:** parked. When they start, the first decks are audio first: Mandarin's tones and Arabic's letter sounds.
- **ASL** (started 2026-10-05): M-Sign, visual only (at the desk, never on walks).
  - **Vocabulary:** the 150 most frequent signs, by ASL-LEX 2.0's frequency ratings from Deaf signers (`data/asl.yaml`, `scripts/asl_vocab.py`).
  - **Videos:** each sign's citation video from ASL Signbank (Hochgesang, Crasborn & Lillo-Martin; CC BY-NC-SA 4.0). It's matched by ASL-LEX's Signbank id and re-encoded small by `scripts/asl_videos.py`.
    - The videos live in the homelab's media folder (`~/helios/mnemosyne/media`, mounted read-only), not in git.
  - **Not used:** ASL Citizen (for research only, no redistribution), ASL-LEX's own videos (no reuse), and Lifeprint (only six clips are CC BY).
  - **Cards:** go to `Lang::ASL`, created on Desktop (`docs/desktop-sessions/2026-10-asl.md`). Grammar (space, classifiers, facial expression) needs a class or Deaf signers, not cards.
  - **Reviewed 2026-10-07:** all 48 approved and written with their videos. The other ~100 signs get fetched and staged when I ask.
  - **Later:** a camera that checks my signing (MediaPipe plus a model for isolated signs) could be its own tailnet page. It's parked.
  - **Later, the form of a sign as well as its meaning** (my idea, 2026-10-29; `docs/embeddings.md`): an M-Sign card is embedded from its gloss alone, so the video adds nothing to search or dedupe.
    - ASL-LEX 2.0 codes each sign's form: handshape, selected fingers, flexion, location, movement, and iconicity. `data/asl.yaml` already matches each sign by its ASL-LEX/Signbank id.
    - Adding a "form" line to each sign's embedding text needs no Desktop change. It would let neighbours find signs that look alike (minimal pairs that differ in one parameter, ASL's version of the ±1σ cards), and families too: initialized signs, and meaning carried by location (thinking at the forehead).
    - The tutor could then teach signs in families, and not one at a time.
  - **Later, helping an ASL database** (2026-10-29): something I'd love to do, outside the phases.
    - Hearing learners can help without speaking for the language: tools and data infrastructure for Deaf-led projects (ASL-LEX, ASL Signbank, STEM sign glossaries), and coding or checking under a Deaf researcher.
    - The signing itself has to come from fluent Deaf signers.
    - The first step is an email to a lab, not building anything.
- **On the review page,** IPA and sign cards have a player (`GET /media/preview`) for the recording or video the card will get, so I can check they match before approving.

## 8. Fluency outside Anki

- **Arithmetica:**
  - A drill with random problems, since FSRS can't model problems that change every time. Mixed operations, fraction↔decimal, powers and logs, and Fermi estimates graded by order of magnitude.
  - It runs as a short Telegram flow or a tiny web app, 5 minutes in a line or before class.
  - Speed and accuracy go to InfluxDB, and the Grafana panel is "time to a correct answer".
  - Anki holds the lookup tables (squares, powers, logs, reciprocals, constants). Arithmetica practises *using* them.
- **Estimating first:** every Fermi or anchor card has an `Anchor` field ("derive it from…"), so the card strengthens a path to the number, along with the number itself.
- **Deriving from a blank page:**
  - Once a month, I re-derive 3 key results from a blank page in Obsidian (`Rituals/Derivations/`).
  - mnemosyne picks them from Core's `type::result` cards with the lowest stability.
  - Any step I get stuck on becomes an M-Error card.

## 9. Feedback loops

All of this has been live since 2026-09-27, and runs at 04:15, after the walk decks and the governor.

- **The leech doctor** (`schedule/leech.py`) looks at the cards I keep failing:
  - **Which cards,** most urgent first: the ones I marked `*`, then Anki's leeches, then cards with 5, 4, and 3 lapses, then FSRS difficulty above 9/10 with at least two lapses. Difficulty alone flagged the whole relearning backlog, so it isn't enough by itself. Cards that are only a picture are skipped, because the doctor can't see them.
  - **How fast:** at most 6 new cases a night. A card comes back only after it lapses again, or when I mark it again.
  - **Diagnosis:** the LLM (route `leech`) gets the canon, the card, its last 20 answers, and its three nearest notes by embedding. It names one diagnosis: an ambiguous cue, not atomic, interference, a missing prerequisite, too long, or fine. Then it proposes one action:
    - **rewrite:** edited in place, which keeps its history. An old note gets a direct upsert on its MnemosyneID, and a mnemosyne note is revised through the Ledger.
    - **replace:** new cards are written, and only once they're in Anki is the old card suspended.
    - **add:** new cards, and the old one stays.
    - **keep:** nothing changes.
  - **Deciding:** I decide on the review page's **Leeches** tab: Apply, Edit, Keep as is, or Dismiss with a reason. Nothing is written before Apply. The mark and the `leech` tag come off once a case is closed.
  - The first real run, on 2026-09-27, found "Van der Waals Equation" too long (it was split into its two correction terms), "cyan light wavelength" an ambiguous cue, and a Hindi digit a case of interference.
- **Metrics** (`project/metrics.py`), for the Anki day that just ended:
  - reviews and minutes;
  - true retention over 30 days, overall and per deck;
  - the **fluency index:** the share of Core answers I got right in under 3 s;
  - due and overdue counts;
  - exam readiness: the share of an upcoming exam's cards I hold at R ≥ 0.9;
  - leeches waiting, new cards let in, and the approval rate by source;
  - **upkeep** (2026-10-07): the minutes I spent deciding cards, batches, review sets, exam maps, and leeches. It's measured from when I decided them: decisions less than 10 minutes apart are one sitting, and each sitting counts its span plus a minute. Batches approved automatically, and Claude's own calls, are left out. It's what the system costs me, next to the review minutes it's there for.

  They're kept in the Ledger (`metric_day`), and also written to InfluxDB's `mnemosyne` bucket once `secrets/influx_token` exists (`scripts/obelisk_secrets.sh` makes a token for that bucket only). The Grafana dashboard is `ops/grafana/mnemosyne.json`. The split between walks and the desk is left out, because Anki's review log doesn't record which deck a review came from.
- **The weekly report** (`project/report.py`) is built in Sunday's 04:15 run and sent to Telegram at 09:00 Chicago time, through the outbox. It covers my load against the budget, upkeep against review minutes, retention, fluency, the leech doctor, exams in the next two weeks with readiness and lectures not carded yet, the three slowest right answers in Core, and the new cards let in.
- **The weekly audit** (2026-10-07, `weekly.py`, the `mnemosyne-weekly` skill): the report says how the week went, and the audit asks why, and changes how mnemosyne works. Sunday's report ends by reminding me. I run it in Claude Code, on my own account (so it spends nothing from the school's allowance).
  - **Evidence** (`GET /weekly`, MCP `mnemosyne_weekly_audit`, read-only):
    - what came in from each source, and how much of it needed me;
    - my edits, field by field, and my rejections in my own words;
    - how the cards I first studied that week are holding, by course and note type;
    - leech diagnoses, and what generation skipped (`card_batch.skipped_json`, since 2026-10-07);
    - questions, mistakes I never tried again, and probes I missed;
    - exams with lectures not carded yet, jobs not done, and load and upkeep.
  - **Reading:** one lecture from the week is read again against its cards for coverage, form, and truth, plus about ten other cards against the canon.
  - **Changes:** to the canon, the golden set, `config/`, cards (new ones through the checked `/inbox`, and existing ones marked for the leech doctor), or small code fixes.
    - Each change cites its evidence, and names the number next week's audit checks.
    - A new canon rule needs three examples, or my word.
    - Nothing changes without my OK, one item at a time.
  - **Record:** `docs/weekly/YYYY-MM-DD.md`. Each audit starts by checking the last one's numbers, so a change that didn't help gets reverted.
- **Claude as my tutor** (`learner.py`, the `mnemosyne-tutor` skill):
  - **Profile:** a learner profile is saved at 04:15. It has:
    - the state of each deck;
    - retention over 30 days, and load against the budget;
    - my memory of each course (cards seen, strong, weak);
    - what I keep failing, and what I missed this week;
    - exams, with readiness and their weakest cards;
    - my own recent reasons for rejecting or editing cards.
  - **MCP tools:** read-only and on every instance, so the propose token is enough: `mnemosyne_learner_profile`, `mnemosyne_search_cards` (every card on a topic, with its retrievability, stability, and lapses), `mnemosyne_exam_status`, and `mnemosyne_card_stats`.
  - **The skill:** it reads the profile once a session, and checks a topic's cards before explaining it. It teaches by asking first and by deriving, spends its time on weak cards over mature ones, and mixes topics. Mistakes and gaps leave a session as proposed cards. It never writes to Anki.

## 10. Phases, and how I know each is done

| Phase | Scope | Done when |
|---|---|---|
| **P0 Hygiene** | `scripts/audit.py` in the repo; re-optimize FSRS; Check Media; dedupe; a dry run of the tag cleanup | The audit JSON is committed and the duplicates are listed |
| **P1 Schema & canon** (desktop) | Note types, presets, moving decks, the migration, speech for arithmetic, the skill's canon with a golden set, the controller map | 500+ cards tagged `mode::audio`, and a 10-minute walk works start to finish on AnkiMobile |
| **P2 Core** | anki-core against a **test user on the self-hosted sync server** first, then the real user; the mnemosyne service; Ledger tables; `/inbox`; Telegram approvals; helios-mcp tools | A card proposed from Claude on the tailnet (MCP tool) or pasted into Telegram shows up on the phone after I approve it, and proposing it again does nothing. claude.ai access waits for the security review. |
| **P3 Ingest** | Paperless poller, Shortcut, writing cards from lectures, the number check, dedupe, syllabus → exams, error cards, Obsidian callouts | A NUEN 201 lecture PDF shared from the iPad turns into tagged cards in under 10 minutes, and one syllabus produces an exam map I confirm |
| **P4 Scheduling** | Walk decks, exam decks, load governor, leech doctor, metrics, weekly report (and since 2026-09-27, the learner model and tutor tools) | My daily time stays within ±15% of the budget for 2 weeks, and an exam deck builds and removes itself |
| **P5 Audio & languages** | SRE speech, neural TTS rendered ahead, the Spanish pipeline, Hindi and French, IPA, M-Ear generation | 60%+ of due cards are ready to hear, and the Spanish Listen/Produce flow is live |
| **P6 Fluency** | Arithmetica, the blank-page derivations, polishing what's written back to Obsidian | The speed trend shows up in Grafana |

P1 alone makes walking useful, and each phase after it builds on the ones before.

## 11. Risks, and decisions I put off

- **How mature anki-core is:** read the fork's code before trusting it. Keep its backups on the NAS. Once a week, compare the desktop export with the server copy (card count, a checksum of the notes).
- **Sync races:** keep server writes batched at 04:15 and right after approvals, and never while I'm reviewing on the phone. If conflicts show up, move approvals into the 04:15 batch.
- **What AnkiMobile can't do:** no JavaScript hooks on the answer, and limited controller support. Everything is designed around keyboard shortcuts.
- **The self-hosted sync server:** already in use (`helios-anki-sync`, Anki's official sync server). Watch its version when updating the Anki apps.
  - Since 2026-09-26, `ops/anki-backup.sh` archives `~/helios/stack/anki-sync/data` every night at 07:30 UTC. It stops only the sync server, for a few seconds, and checks the copy. It keeps 30 daily and 12 monthly copies in `/mnt/data/helios/backups/anki/` (`docs/deploy.md`).
  - Still open: a copy off the machine. The archives, and the Helios bundles, live on the homelab's own data disk.
- **The school gateway's limits** (found 2026-10-07): $10 of tokens a day (reset at 00:00 UTC), 1,000 requests and 100k tokens a minute. The API can't report usage, and both limits come back as HTTP 400 "Rate Limit Reached".
  - `generate/llm.py` recognizes it (`RateLimited`). It waits 30, 60, then 120 s, then pauses every call for 10 minutes. Jobs don't count it as a try, and never tag an error for it (`pipeline.charged`).
  - Lectures go in parts of `limits.chunk_pages` (24) page images, so one request stays under 100k tokens. PHYS 207 L09's 55 slides didn't.
  - While lectures wait, Telegram nudges me once a day (`notice`). A Claude Code session can card them on my own account: `mnemosyne_stuck_documents`, then the canon, then `mnemosyne_settle_document`, which records the slides and marks the job done (it refuses unless cards were proposed for it). See `.claude/skills/mnemosyne-cards/stuck.md`.
  - No paid fallback (my call, 2026-10-07): I approve any spending of my own money each time, so there's no API key. Whatever doesn't fit waits for the reset, or gets carded in a session.
- **Ollama and the GPU:** dedupe's embeddings come from Helios's Ollama, which needs the RTX 2080. On 2026-10-02 an unattended NVIDIA update left the driver's kernel module and its libraries mismatched until a reboot (Oct 4), and every pipeline run failed at dedupe.
  - Dedupe now falls back to exact matching and holds every card for review.
  - The homelab's `ollama-gpu-guard.sh` (every 15 minutes) restarts Ollama if it comes up on the CPU.
  - Still open: keeping NVIDIA packages out of unattended upgrades.
- **Copyright:** lecture slides are processed privately and never published. Keep the attribution fields for Tatoeba and Wikimedia audio.

## 12. Tools I looked at

| Status | Tools |
|---|---|
| Use | Anki 26.09's own features (FSRS-6, load balancer, easy days, Auto Advance, MathJax); FSRS Helper (for surgery on desktop); the AnkiMCP add-on 124672614 (for Claude Code sessions on the laptop) |
| Fork | `raslab/anki-sync-mcp` → anki-core |
| Reference | `anki-connect-server` (AGPL, headless); `Obsidian-Anki-Sync` (clozes inside math) |
| Skip | Obsidian plugins that depend on AnkiConnect, as a backbone; consumer AI card generators; Guru remote (desktop only) |
