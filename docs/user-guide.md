# mnemosyne: the user guide

This is everything mnemosyne does for you, and how to use it. The rest of the docs explain how it's built, and this one
is about what to do. (Updated 2026-10-24, with videos, clips, and the learn-and-make loop.)

**The idea:** you read, annotate, and ask questions the way you already do. mnemosyne turns that into cards that pass
the canon. It checks every number, holds anything uncertain until you say OK, and schedules it all around your exams
and your daily budget. It also gives Claude a memory of what you know, so it can tutor you. Anki is only where you
review.

## I want to…

| I want to… | Do this |
|---|---|
| card a lecture | Share the annotated PDF to the **→ Mnemosyne** Shortcut (the course, then `slides`). The cards come in about 10 minutes. |
| add more notes to a lecture I already sent | Share the newer PDF the same way. Only new slides, or ones with new marks, are carded. |
| card a textbook section | On the review page, open the **Read** tab and pick the book and section. Or scan your own pages into Paperless, tag them `mnemosyne`, and title the scan "Chen 2.3". |
| card a research paper | The Shortcut, with the kind `paper`, course **none**, and a title like "Smith 2025 - Short title". Or file it in Paperless as type Paper with the `mnemosyne` tag. |
| learn from a thesis | Put it in Calibre and ask Claude to add it as a book. |
| get a returned exam debriefed | Upload it to Paperless as type Exam (for homework, Assignment plus `graded`). |
| prep for an exam | File the review sheets and practice exams you've worked (titled like `MATH 309 Exam 1 Review`), then tell Claude Code "prep me for MATH 309 Exam II". |
| make cards in a conversation | Tell Claude "mnemosyne this" or "card this". |
| approve or fix waiting cards | The review page (`http://<obelisk>:8110/review`), or the Telegram buttons. |
| study for an exam | Open `~Exam::<course>-<exam>` from the deck itself, or ask Claude "what should I study?". The whole timeline is in [Before an exam](#before-an-exam). |
| be quizzed or tutored | Ask Claude anything about a course, or say "quiz me on…". It knows which cards you hold. |
| get a practice problem | "Give me a problem from Griffiths 2.3", or "a University Physics problem on Gauss's law". |
| find where my books cover something | "Where does my book explain the method of images?" |
| fix a card I keep failing | Press `*` on it while you review. The leech doctor proposes a fix the next morning. |
| make mnemosyne better at writing my cards | On Sundays, after the report, say "run the weekly audit" in Claude Code. Claude reads the week, reads one lecture again against its cards, and proposes changes with the evidence for each. You OK them one at a time, and the record goes in `docs/weekly/`. It takes about 20–30 minutes. |
| card lectures stuck on the school gateway's limit, now | In Claude Code, say "card my stuck lectures". Otherwise they card themselves after 6–7 p.m. Central. |
| keep a question | Write it on the slide, ending in "?", or ask Claude and it logs it. |
| practice one subject on purpose | Study `~Focus::Plasma::New` and `::Due`. Another focus can go in `config/budget.yaml`. |
| add a book | Put the PDF in Calibre, then ask Claude to add it. |
| learn from a lecture video | Ask Claude about it, or run `uv run scripts/watch.py <link>` in Claude Code. It reads the captions and key frames, then points you to the right moment. |
| get an animated clip of a concept | "Make a clip of <idea> for <course>, in my look." It's computed on amanim, in the glowing look, and shows up on `/watch`. |
| take apart an animation I love | Write down what you think works, then say "let's dissect <link> from 1:20 to 1:50". What you find goes into amanim's `TASTE.md`. |
| learn, make, and keep it all in one go | [Learn it, make it, keep it](learn-and-make.md) walks through the whole loop. |

## Reviewing

- **Where:** AnkiMobile on walks, and Anki Desktop on the laptop. Everything syncs through `helios-anki-sync` on the
  homelab, not AnkiWeb.
- **The controller** (an 8BitDo Micro in Keyboard mode): space shows the answer, and 1, 2, 3, 4 are Again, Hard, Good,
  and Easy. `r` replays the audio, `*` marks a card for the leech doctor, `-` buries it, and ⌘Z undoes.
- **Your budget** is set in `config/budget.yaml`, as minutes on walks and minutes at the desk. The load governor looks
  at the reviews the week already holds, and lets in as many new cards as that leaves room for, split between the walk
  and desk decks.
- **Decks:**
  - `Now` holds this semester's courses. `Core` holds what doesn't expire: anchors, math, conversions, and books and
    papers you read on your own. `Lang::*` holds languages (Spanish, Hindi, French, IPA, ASL).
  - `~Walk::New` and `~Walk::Due` are rebuilt every morning for walks.
  - `~Exam::<course>-<exam>` appears 10 days before each exam and removes itself afterwards. Study it from the deck
    itself, not from the `~Exam` parent.
  - `~Focus::Plasma::New` and `::Due` give 5 new plasma cards a day, plus anything weak, weakest first.
- **Everything scheduled runs at 04:15** Chicago time, just after Anki's day rolls over at 04:00. That's the filtered
  decks, today's limits, the metrics, the leech doctor, and the learner snapshot.

## Getting cards in

### Lectures (automatic)

Annotate on the iPad, then share to **→ Mnemosyne** (setting it up: [`ipad-shortcut.md`](ipad-shortcut.md)). It files
the PDF in Paperless as type Lecture with the course tag, and the cards arrive in about 10 minutes, with a Telegram
message.

- **Your marks matter most.** A red ★ or "card idea" means it has to become a card. A line ending in "?" is a question,
  and a starred question comes first. Highlights and notes are the next things carded, and Paperless notes on the
  document count too ("this is on the exam").
- **Send it again** after adding notes. Only new or newly marked slides are carded, and the old copy goes to
  Paperless's trash. A deck reused for the next lecture is recognized too.
- Lectures come in by default. Anything else needs the `mnemosyne` tag.

### Textbook readings

- **From the ebook:** on the review page, open the **Read** tab and pick a book, then a section (`2.3`), a chapter
  (`ch 2`), or pages as they're printed (`p 39-47`), up to 45 pages at a time. The cards wait on the Waiting tab.
- **From your own copy:** scan the pages into Paperless, tag them `mnemosyne`, and title the scan with the book and the
  place ("Chen 2.3", "Griffiths-QM 4.4", "young 21.3"). Your marks come first, and the ebook's text comes along as a
  reference. A scan without a title like that waits on the Read tab until you say which book and section.
- **Which course:** a course textbook's cards go to `Now` with the course tag. University Physics follows the
  chapter: ch 21–32 are PHYS 207, ch 17–20 and 33–36 are PHYS 221, and the rest is self-study. Books you read on your
  own go to `Core`.
- Each book's name for scan titles is in `config/books.yaml` (for example `griffiths-em`, `griffiths-qm`,
  `griffiths-particles`, `susskind-qm`, `susskind-cm`, `young`, `chen`, `leon`, `haberman`,
  `hibbeler-statics`, `hibbeler-dynamics`, `strang`, `grady`, `bossavit`). Hibbeler's two halves each number their
  pages from 1, so a scan title or a reading names the half: "Statics 4.3", "Hibbeler-D p 27".

### Research papers

- **File it** with the Shortcut's `paper` kind (course **none**, unless a class assigned it), or in Paperless as type
  **Paper** with the `mnemosyne` tag. A paper without the tag is only stored.
- **Title it "Author Year - Short title".** The title becomes the cards' tag (`src::paper::smith-2025-…`).
- **Annotate it** like slides. Your stars and questions come first.
- **What you get:**
  - 5–12 cards on the core of the paper: the question, the key idea, the headline result with its uncertainty, what
    it beats, a trick worth reusing, and the caveat. Every claim is attributed and dated ("Smith et al. (2025)
    report…"), so when a later paper disagrees, it adds a card, and the old one doesn't become wrong.
  - **Before you read,** in the paper's Obsidian note: what the paper assumes you know, how well you hold each piece
    (held, weak, or no cards), and where your books cover the gaps. It's worth shoring those up first, and the tutor
    will offer to.
  - Your questions, in the same note. The ones about where the field is going can go to Hyperion.
- Paper cards always wait for you to review them. Annotate it again and file it under the same title, and only what's
  new gets carded.
- **Theses** count as books. Put one in Calibre, ask Claude to add it, and read it chapter by chapter.

### Returned exams and homework

Upload the graded scan to Paperless as type **Exam** (for homework, **Assignment** plus the `graded` tag). If nobody
wrote why you lost a point, mark it against the key, or add one Paperless note per miss.

- **The debrief** lands in the exam's Obsidian note: the score, how ready the exam deck said you were the day before,
  and each miss as a task.
- Conceptual misses become error cards, which wait for your review. Careless ones are logged, so patterns show up.
- Before the next exam, the tutor gives you fresh versions of each trap and logs every try, so the note shows how many
  went cleanly. Tick a miss in the note once you've beaten it. Two clean tries on different setups is a fair bar.
- If the scan doesn't show the full score, tell Claude the real one, and the debrief keeps it.

### Syllabi and exams

Upload a syllabus (type Syllabus, with the `mnemosyne` tag). Exam dates come from your calendar, and the syllabus says
which lectures each exam covers. You confirm that on the review page's **Exams** tab. Ten days before, the exam deck
builds itself and starts bringing those lectures' cards back more often.

### In a conversation

- **"mnemosyne this",** with slides, notes, or a passage attached: Claude writes cards by the canon and proposes them,
  and they wait for you. Large batches go to the review page's **From Claude** tab.
- **Telegram:** each batch arrives with approve and reject buttons. Pasting a `mnemosyne-cards` block makes a batch.

### Languages

IPA sounds (with recordings) and ASL signs (with videos) are carded from lists I curated. Spanish, Hindi, and French
share the `Lang::*` decks. Each gets a share of the new cards (`config/budget.yaml`).

## Deciding what goes in

Nothing reaches Anki without passing the canon, the number checks, and dedupe. Anything uncertain waits for you.

- **The review page** (`http://<obelisk>:8110/review`, worth adding to your home screen):
  - **From Claude:** batches Claude sent in a session.
  - **Waiting:** every card held for you. Approve, edit, or reject it, and a reason helps the canon learn.
  - **Questions:** your open questions.
  - **Read:** card a textbook section, and name the book for scans waiting on one.
  - **Leeches:** the leech doctor's proposals.
  - **Exams:** exam maps to confirm, and how well each exam is covered.
- **Telegram's** buttons do the same for whole batches. Whichever you use second says "Already…".
- **Changing a card that's already in Anki:** ask Claude. The edit goes through with a reason, and updates the note in
  place.
- **Numbers** are never taken from the model on trust. Every card with a number is checked for units, and against
  CODATA or `data/anchors.yaml`. A paper's own numbers can't be checked that way, so those cards always wait for you.
- **"Similarity check unavailable"** on a card means dedupe couldn't reach the GPU. Nothing is lost, and the cards
  just wait.

## Studying with Claude

Any Claude with the Helios MCP (Claude Code, or Claude Desktop on the tailnet) can read your memory and your books. The
skills (`mnemosyne-tutor`, `mnemosyne-exam`, `mnemosyne-books`, `mnemosyne-cards`, `mnemosyne-weekly`) tell it how to
use them.

- **It knows what you hold.** Before explaining anything, it checks your cards on it: what you own (so it builds on
  that), what's fading (one question brings it back), what's weak (worth teaching), and what you've never carded.
- **It teaches the way your system is built.** It asks before it tells, derives from what you already own, comes at
  weak cards from a new angle, mixes topics, checks how sure you are, and looks at limits and asymptotes.
- **It uses your books.** It quotes and cites the book you actually use ("Griffiths QM, 2.3, p. 39"), in that book's
  notation. It gives practice problems one at a time, cited, and lets you work them first. University Physics has the
  answers to odd problems, so it can check those.
- **It starts from your open questions, open mistakes, papers, and the next exam.**
- **What comes out:** proposed cards for gaps and traps, which wait for you, and your questions, logged.
- **Before an exam** (`mnemosyne-exam`), it reads the exam's lectures and the prep material you filed or hand it, and
  solves the practice exams against the keys. Then it probes the cards you hold, with one question a step past each
  card, for about 15 minutes. A card you can use becomes a hook the sheet builds on, and one you can only recite
  becomes a gap it spends its space on. You get a cram sheet (with a quiz mode, on your phone), worked solutions, and
  your own formula sheet when the course allows one.
- **Things to say:** "quiz me on Gauss's law", "what should I study tonight?", "explain spin from what I know",
  "give me a Griffiths problem on the harmonic oscillator", "what does Young say about thin films?", "I keep
  forgetting the Debye length", "go through my open mistakes for PHYS 207".
- On claude.ai the tools wait for a security review, so the skills fall back to asking you.

### Keeping the skills current

The skills ship as the `mnemosyne` plugin from this repo (`.claude-plugin/marketplace.json`).

- **Claude Code on the laptop** (the terminal and the desktop app's Code tab share it): run
  `claude plugin update mnemosyne@mnemosyne`, then restart (or `/reload-plugins`). The marketplace has auto-update
  on, so new versions usually download by themselves when a session starts, and apply at the next one.
- **claude.ai, the desktop app's chat, and the phone and iPad apps:** add the plugin to your account once, in
  **Customize → Plugins → Add**, from the GitHub repo `almondshawarma/mnemosyne`. It's private, so claude.ai needs
  access to it. Skills from a plugin on your account load in chat on the web, desktop, and mobile apps, and the plugin
  also syncs into Claude Code as `mnemosyne@synced`. Then uninstall the command-line copy, so the skills don't load
  twice.
- **On the phone, the tools don't come along yet.** The Helios MCP only answers on the tailnet, and claude.ai runs
  connectors from Anthropic's cloud, so mobile chat has the skills but not your cards or books. The tutor says so, and
  works from what you tell it. Full tools on mobile need the MCP exposed, which waits for its security review.

## Before an exam

What happens by itself, and what's up to you, from the first lecture to the graded copy (PHYS 207 Exam II on Oct 21 is
the example).

1. **Every lecture, as it's taught:** share the deck to the Shortcut the same day, annotated or not. Its cards come
   in at 04:15 the next morning, as part of the day's new cards (`Now` gets 45% of them). When you finish annotating
   it later, send it again. Only the new or newly marked slides get carded, and your questions are picked up.
2. **Every day:** review in Anki, on walks and at the desk, within your budget. That's the whole daily job. The
   governor decides how many new cards come in, and the walk decks take whatever has audio.
3. **When old exams and keys come out** (on Canvas): put them in Downloads, or file the ones you've worked in
   Paperless, titled like `PHYS 207 Exam II Practice 2025`. Do the same with the exam's **formula sheet**, titled
   `PHYS 207 Exam II Formula Sheet`. Keys and sheets you just downloaded don't need filing.
4. **T−10 (Oct 11, 04:15):** `~Exam::PHYS207-Exam-II` builds itself from the mapped lectures. It holds every card you
   haven't seen, plus every card you have seen whose recall is below 85%, weakest first. The bar rises to 95% by the
   day before. Study it from the deck itself, every day, before anything else. While it exists, its cards leave the
   walk and new decks.
5. **Any time before the probes:** "work through the PHYS 207 Exam II practice exams with me" gets you worked
   solutions. That's a LaTeX PDF in Downloads, with every problem solved and checked against the key, the trap each
   wrong answer sets, the exam's split by topic, and what the equation sheet leaves out. It's already done for Exam II.
6. **About 3–4 days out (Oct 17–18), the probe session.** In Claude Code, say "prep me for PHYS 207 Exam II". It takes
   about 15 minutes, one question at a time, each a step past a card you hold: use it somewhere new, predict a limit,
   or pick the method. Answer without notes. Every answer is logged.
   - A card you can use becomes a **hook.** The cram sheet starts from it and climbs to what the exam asks.
   - A card you can only recite becomes a **gap.** The sheet spends its space there, with a derivation to work on
     blank paper and a fresh problem hidden under the quiz blur.
   - Open mistakes from Exam I come back as fresh problems with the same trap.
7. **Right after the probes:** the **cram sheet** (HTML with a quiz mode, published as a private Artifact so it opens
   on your phone, and saved in Downloads), your own **formula sheet** for courses that allow one (NUEN 201), and
   proposed cards for the gaps a card would fix (on the review page's Waiting tab).
8. **The night before:** the cram sheet's last section, 5–8 things to work out from a blank page. If they all come out
   clean, stop.
9. **Afterwards:** upload the graded copy (Paperless, type Exam). The debrief puts your score next to the deck's
   readiness and the probes, and turns conceptual misses into error cards. The exam deck removes itself the day after
   the exam.

## Your questions

Every question you write on a slide, or ask Claude, is kept, with a short answer, a sharper version of it, and a kind
(clarify, mechanism, predict, connect, apply, verify).

- They land in the lecture's (or paper's) Obsidian note as tasks. Tick one off when you've got it.
- The ones that reach past the course go to Hyperion as investigations.
- The tutor brings them back up, and the Sunday report shows how your questions are changing.
- Dataview queries for every open question are in [`obsidian-questions.md`](obsidian-questions.md).

## Your books

- **The library is Calibre,** on the homelab. mnemosyne knows each book's chapters, sections, and printed page
  numbers.
- **Status tags** on every book in Calibre tell any AI how to read it without guessing: `ai:born-digital` or
  `ai:scanned`; `ai:text-clean`, `-math-garbled`, `-ocr`, or `-none`; `ai:read-text` or `ai:read-images-for-math`;
  `ai:outline-sections`, `-chapters`, or `-none`; and `mnemosyne:<key>` for the books it can read.
- **Most textbooks are "math-garbled."** Their PDFs lose the math symbols in the text layer, so equations are read from
  the page images. The ones with clean text are University Physics, Scherz, and Nahin. Boyce has no text at all (a
  scan without OCR).
- **Adding a book:** put the PDF in Calibre (Calibre-Web's upload, or `~/helios/stack/books/ingest`), then ask Claude
  to add it. It checks the outline, the page numbers, the bookmarks, and that the PDF is only the book (the University
  Physics file had another book merged into it), then tags it.
- **Calibre or Paperless?** If you'll read it chapter by chapter over weeks (a textbook, a thesis), Calibre. If you'll
  read it in one sitting and annotate it (a paper, an article), Paperless.

## Seeing how it's going

- **Every Sunday at 09:00,** a Telegram report: the week's load, retention, fluency index, backlog, exam readiness,
  and your questions.
- **Exam readiness** (the share of an exam's cards you hold at 90% or better): ask Claude, or look at the review page's
  Exams tab.
- **Grafana** dashboards, once the InfluxDB token is set up ([`deploy.md`](deploy.md)).
- **Obsidian:** each lecture, paper, and exam has a note in `Sources/Paperless/`, with mnemosyne's block (questions,
  debriefs, "Before you read") under the line that marks the rest as yours.

## When something seems off

- **No cards after uploading a lecture:** check that Tailscale was on, that the Telegram message came, and the
  document's tags in Paperless. `mnemosyne-error` means two tries failed, so ask Claude to look.
- **Lectures waiting on the school gateway:** the gateway's allowance is $10 of
  tokens a day, reset at midnight UTC (6–7 p.m. Central), and 100k tokens a minute. When the day's allowance is spent,
  lectures wait. They retry at every poll without using up a try, and card themselves after the reset. Telegram says
  so once a day (⏳). To card them now on your own Claude account, open Claude Code and say "card my stuck lectures".
  It reads each deck, writes the cards by the canon, keeps your questions from the slides, and marks the lecture done,
  so the pipeline doesn't card it twice. Long decks are carded in parts of 24 slides, so no one request breaks the
  per-minute limit.
- **Cards say "similarity check unavailable":** the GPU needs attention. Check `nvidia-smi` on the homelab. A driver
  mismatch needs a reboot, outside 04:00–04:45.
- **A lecture went in under the wrong course:** ask Claude to refile it (`POST /pipeline/document/{id}/refile`, with
  the right course, and the lecture number if its title doesn't have one). It moves as if it had been sent there in
  the first place: the title and course tag, its cards' lecture tag and Source, your questions, and, if that course
  already has a copy of the deck, the usual re-share. Uploads now refuse a file named for one course ("MATH 309 L07 -
  …") when another course was picked, and the Shortcut's notification says "NOT filed" and why.
- **A card is wrong or badly worded:** press `*` on it, or ask Claude to revise it.
- **Backups:** the Anki server is archived every night (30 daily and 12 monthly copies), along with the whole Helios
  stack.

## Where things live

| Thing | Where |
|---|---|
| Review page | `http://<obelisk>:8110/review` |
| Animated clips | `http://<obelisk>:8110/watch` |
| How clips look, and why | [the clips skill](../.claude/skills/mnemosyne-clips/SKILL.md), amanim's `TASTE.md` |
| How cards are written | [the canon](../.claude/skills/mnemosyne-cards/SKILL.md) |
| Courses, books, budget, topics | `config/courses.yaml`, `books.yaml`, `budget.yaml`, `topics.yaml` |
| Design and phases | [`PLAN.md`](../PLAN.md) |
| Running it | [`deploy.md`](deploy.md) |
| The iPad Shortcut | [`ipad-shortcut.md`](ipad-shortcut.md) |
