---
name: mnemosyne-exam
description: Prepare Aman for an exam from everything it covers and everything he already holds. Gathers the exam's lectures, practice exams, keys, and professor reviews (from Paperless through the mnemosyne tools, plus any he uploads), solves them, maps his Anki memory onto them, probes whether the cards he holds are ones he can use, then writes a cram sheet, worked solutions or a full review guide, and the formula sheet the course calls for (drafting his own, or explaining the provided one line by line). Works with whatever the course gives: practice exams, slide examples, a priority list, or only lectures. Use when he says "prep me for", "exam on…", "cram sheet", "formula sheet", "review guide", "go through the practice exams", or shares old exams, keys, or review sheets before a test.
---

# mnemosyne-exam

An exam prep session. It turns three things into the documents Aman studies from:

- **what the exam covers**: its lectures, the practice exams and keys, the professor's review sheet;
- **what he holds**: his Anki memory (mnemosyne's learner model), his graded mistakes;
- **what he can do with it**: a probe session before anything is written.

A card he holds is a claim that he can recall something, not proof that he understands it. Use the cards he holds
as **hooks**: name the card, then show the step from it to the higher-order thing the exam asks for. Test the hooks
first. What fails, and what has no card at all, gets the most space.

Read `mnemosyne-tutor` for how to teach to his memory (retrieval first, derivation-led, his mistakes) and
`mnemosyne-books` for his textbooks. This skill is the exam-shaped version of both. A guide to a concept that isn't
for a coming exam ("walk me from X to Y", "help me really understand X") is `mnemosyne-guide`'s instead.

**Iterative prep.** When he asks to build the set as lectures arrive (PHYS 221 Exam 3 was the first), keep the
sources in `docs/exam-prep/<course>-<exam>/` with a `STATUS.md`: the iterations so far, the steps for the next one,
open items, the build commands, and the cram sheet's Artifact URL (republish to it). Each iteration adds the new
lectures' examples, guide sections, kernels, sheet lines, and drills, then re-maps his cards: hooks move from
other courses' cards to this exam's own as he reviews them, and probes start once a lecture's cards are mostly
seen. When the practice problems arrive, the set is finalized around them (§3).

## 1. The pack

Start with **`mnemosyne_exam_pack(course, exam)`** (`exam` like "Exam II"; empty means the next one). It returns:

- `exam`: the date and its lectures. When it isn't mapped (no lectures), ask him which lectures it covers and point
  him to the review page's exam map. Don't guess the scope.
- `unmapped_lectures`: lectures the Ledger saw before the exam that are numbered past the map's last one, and gaps
  in its numbering (`unmapped_hint` says it in one line). Ask him about each before anything else, and he adds the
  ones the exam covers on /review's exam map. A lecture not yet carded or filed can't appear here, so an empty list
  proves nothing: §2's map check still runs.
- `rules`: what the room allows. `sheet: own` means he writes his own formula sheet (§5d), `provided` means
  the course hands one out (the cram sheet gets a "not on your sheet" section), and `unknown` means you ask him. Then
  add the answer to `exam:` for that course in `config/courses.yaml` (you're in his repo in Claude Code), and commit.
  `output`, when set, names the document set to write (§5).
- `formula_sheet`: what the room hands him, item by item, when he has filed this exam's sheet. It differs from
  exam to exam. When it says "not filed yet", ask him for it (a photo or PDF is fine), and file it as a study
  material (§5g, role `formula-sheet`). Without it, "not on your sheet" is a guess, so label it as one.
- `lectures`: each one's Paperless `docs`, its card `query`, counts (`strong` = hook candidates, `held`, `weak`), and the
  `questions` he wrote on its slides. An open question is a confusion: probe it, and answer it in what you write as
  well (a "You asked" box in the review guide, §5b).
- `prep`: review sheets, practice exams, and keys he filed, each problem mapped to lectures and topics, with what he
  did on it (`his_status`, `his_marks`) and its card coverage. `uncovered` lists problems no card touches.
- `open_mistakes` (from graded work) and `probes` (earlier sessions' passes and misses).

**Unfiled inputs don't block.** When the pack says the formula sheet or a lecture's docs aren't filed but he has
uploaded them to the chat, work from the uploads. At the end, offer to file them in Paperless (§5g) so the next
pack, and the study zone's buttons, have them.

## 2. Gather everything

**Read every lecture deck first, before any prep material.** Use `mnemosyne_doc_read(doc_id, pages)`, 8 pages a
call, following `more`, for every deck in `pack.lectures`. Read the page images: his handwriting, stars, and questions
on the slides are his priorities and confusions (`config/annotations.yaml` explains his marks). Don't skip this
because the pack's counts and problem maps look complete. They summarize the lectures; they don't teach what's in
them, and the map check below needs that. (NUEN 201's final, 2026-12-01: the decks were read only when he asked.)

**Then check the map against the exam, before solving anything.** List the topics that the review list, the
professor's priorities, and the past exams test. Find each one in a mapped lecture, either in its slides or in its
cards (`mnemosyne_search_cards` on the lecture's `query`). A topic that no mapped lecture teaches usually means the
map is missing a lecture:
- Search Paperless (Helios `search_documents`, e.g. "NUEN 201 L20") for lecture numbers past the map's last one,
  and for gaps inside its range.
- Ask him by name: "The review list has tunneling, and L15–L19 don't teach it. Is there an L20?" A lecture that
  isn't filed yet comes as an upload. One he confirms goes on /review's exam map.

Don't solve around the hole. NUEN 201's final was mapped to L15–L19. Its review list and both past exams tested
tunneling and degeneracy, which were taught in an L20 not yet in Paperless, and the set was built before anyone asked.
A topic from before the map (a cumulative final) is a hook from that earlier lecture, not a missing one.

- **Prep material in Paperless:** `pack.prep` already lists its problems; read the documents themselves for the
  statements and figures.
- **Uploads:** he files only what he has worked or marked. Practice exams and keys he hasn't touched come as files
  he gives you (often in `~/Downloads`). Ask whether there are any before you start solving.
- **His textbook:** `mnemosyne_books` / `mnemosyne_book_problems` for the sections the lectures follow, and as a
  bank of fresh problems.
- **Slide labels that cite the book** ("cf. Problem 15.54", "Exercise 15.22"): pull the book's version with
  `mnemosyne_book_read` and solve both. MyLab uses the book's numbers, and the slide often has different numbers,
  only ratios, or a different problem under the same label. Say which is which.
- **His record:** the open mistakes in the pack, and the course's results in `mnemosyne_learner_profile`
  (`graded.results`: score next to readiness the day before).

**Courses differ in what they give you.** One has practice exams and keys, one has exam examples on the slides and a
priority list, and one has nothing but lectures. Use what exists. When there's no practice material, build the problem
set yourself:
- the lectures' own worked examples;
- his graded homework (`mnemosyne_learner_profile`);
- end-of-chapter problems for the sections the lectures cover (`mnemosyne_book_problems`).

Predict what the exam will ask from where the lectures spent their time, his stars, and anything the professor said
about the exam, and label it as a prediction everywhere it appears.

## 3. Solve, then map

1. **Solve every practice and review problem yourself, before looking at the key.** Then check against the key and
   say where they disagree; keys are sometimes wrong or ambiguous. Every number gets a units and limits check.
   Constants come from `data/anchors.yaml` or CODATA, never from memory.
2. **Find the exam's shape:** the topic distribution across the old exams, the formats, and the point values. Find
   the archetypes that repeat (his 207 sheet had twelve), the traps the distractors are built from, and the red
   herrings. With no old exams, predict the shape from the syllabus and the lectures, and say it's a prediction. Note the professor's priority list when there is one ("the most typical problems"; ★ in the documents),
   and whether past exams reused slide examples with the numbers changed (PHYS 221's Exam 1 did). If they did,
   write one **number-swap drill** per priority archetype: the same problem with new numbers, its answer computed
   in code, not by hand.
3. **Audit the provided formula sheet** (`sheet: provided`): re-derive every line from its origin and check its
   signs, factors, and units against the solved problems. Sheets have errors (PHYS 221 Exam 2's had
   `p = -BkA sin(kx - ωt)` where `+` is right for `y = A cos(ωt - kx)`). Flag each error in the cram sheet and in the
   formula sheet file (§5b), with the fix and how to see it.
4. **Map his memory onto it.** For each idea the exam tests, run `mnemosyne_search_cards` with the lecture's `query`
   and the problem's `topics`. Also search other courses' tags: a hook often comes from another course (canon 22's
   home domain), e.g. Gauss's law from PHYS 207 inside a NUEN problem. Sort each idea into one of:
   - **hook candidate**: a strong card (R ≥ 0.9, mature) on the idea or the thing right under it. Early in a
     semester nothing is mature yet; then take `held` cards (seen, R ≥ 0.85) and say so, since a young card is a
     weaker claim;
   - **fading**: seen, R < 0.9;
   - **weak**: R < 0.8 or 3+ lapses;
   - **gap**: no card, or `uncovered` in the pack.

## 4. Probe the hooks (about 15 minutes, before writing)

The point is to learn which cards he can *use*. One question per hook candidate, heaviest exam weight first, 8–12 in
all. Fold in his open mistakes too: a fresh problem for each, as in tutor §3a.

- **The question takes one step up from the card.** Never the card's own question. Ask him to:
  - apply it in a new setup;
  - predict a limit or a sign;
  - pick the method and say why;
  - find the assumption that breaks;
  - or derive the next result from it.
- **Ask one at a time**, then wait for his answer. Give no hints unless he asks.
- **Log each one** with `mnemosyne_log_probe`:
  - `hook`: the card's prompt; `note_id` when the hook is one card;
  - `question`, `right`, `hints`;
  - `note`: what broke, or how he did it.

  Log the misses too. A mistake's fresh problem goes to `mnemosyne_log_attempt` instead.
- **A pass makes the card a hook:** the sheets build on it in one line. **A miss makes it a gap:** he recalls it but
  can't use it yet, which is the most valuable thing this session finds. Say so plainly.
- **If he's short on time**, probe the 5 heaviest and go.

**Skip a lecture's probe** when its cards are almost all unseen, or it has no cards. There's nothing to test yet,
and every idea in it is a gap. Say so in the final message, list those lectures, and offer to card them through
`mnemosyne-cards`.

## 5. Write

Everything follows the shape of his own exam sets (`examples/`), which he liked. Write first-principles,
limits-first, and dense. Don't re-explain a probed hook; spend the space on the gaps.

**Pick the set.** Two separate choices; every course gets a cram sheet (§5a).

1. **The format** of the teaching and solutions, from `rules.output` (`config/courses.yaml`):
   - **`html-set`:** a review guide, solutions, and the cram sheet as HTML, with PDFs of the guide and cram sheet
     (§5b). Use it when the exam is derivations and worked examples he needs taught, not just solved.
   - **`latex`:** the cram sheet plus LaTeX worked solutions (§5c). Use it for proof-heavy math and typeset keys
     (MATH 309).

   When `output` isn't set, pick one, say which and why, and once he's happy with it, record it under that course's
   `exam:` and commit.
2. **The formula sheet**, from `rules.sheet`, whatever the format:
   - **`provided`:** audit it (§3) and explain it line by line (Formula Sheet Explained, §5b, item 4).
   - **`own`:** draft his sheet with him (§5d). It's LaTeX in either format, because it's a printed page sized to a
     rule.
   - **`none`:** no sheet document. The cram sheet's "night before" list is what he carries in his head.

### a. Cram sheet

HTML with MathJax and a **quiz mode**: a sticky checkbox blurs each kernel until he taps it
(`examples/quiz-mode.html` has the CSS and JS; the HTML set's `style.css` has it built in). Publish it as a private
Artifact so it opens on his phone, and also save the file. In order:

1. **How to use this:** a timed plan for the last hour or day.
2. **What the exam tests:** the distribution table from the solved exams, formats, and point values (or the
   predicted shape, labeled as one, §3).
3. **Triage:** "asked for → machine" or "trigger → tool". This is the classification step he does before writing
   anything (207's "10-second triage", 221's "Trigger → tool").
4. **Hooks:** for each probed hook, write *You hold:* the card he has (its prompt, near verbatim), then *Step up:*
   the chain from it to what the exam asks, one move per line, then *Check:* a limit or the units. This section is
   the reason the skill exists: it starts from his memory and climbs.
5. **Gaps:** probe misses, weak cards, and uncovered ideas, with the most space. For each: the idea from first
   principles, the derivation he should reproduce on blank paper, one worked example, and a fresh problem with the
   answer under quiz blur.
6. **Kernels and archetypes:** each pattern that repeats, what it looks like, its recipe, and where it was seen
   ("F25 Q16"). With a priority list, one quiz card per ★ problem.
7. **Number-swap drills** (when exams reuse examples, §3), as quiz cards.
8. **Traps**, ranked by how often they cost points, then **red herrings** and **sanity checks**.
9. **Not on your sheet: carry it in** (when the sheet is `provided`): what the solved problems needed that
   `formula_sheet` lacks, where the sheet gives a result only in a form he must rearrange, and the sheet's errors
   from the audit (§3).
10. **Exam-hall protocol** from the format and length: passes, timing, partial-credit tactics.
11. **The night before:** the 5–8 things to reproduce from a blank page. If they all come out clean, he's ready.

### b. The HTML set (`output: html-set`)

The Review Guide and Worked Solutions follow the **document canon** (`mnemosyne-guide/document-canon.md`): sources
in his order, printed slide text vs his ink, every step's reason named, slide by slide with nothing waved away,
connection boxes across courses, every citation a link that opens at the page, and verification in code. The canon
is about writing; this section is about the exam's shape.

Self-contained HTML files built from pandoc markdown by `examples/html-set/` (its README has the commands, the
include syntax, and the box markup). `examples/phys221-exam2.md` is the reference set: start from a copy of its
sources and keep the parts this course's material supports. The build makes whichever documents have a source file.

1. **Review Guide** (`guide.md`): teaching from first principles in chapter order. It opens with the professor's
   priority list, if he gave one, as a table of where each problem is worked; otherwise with the exam's shape (§3).
   Every problem the material offers is worked in place: slide exam examples, practice and review problems, or,
   when there are none, the problem set you built (§2). The box types:
   - **intuition**: the physical picture;
   - **derive**: every step, none skipped;
   - **trap**: what costs points;
   - **key**: what he carries into the room;
   - **asked**: "You asked", one for every open margin question in `pack.lectures[].questions`, answered where its
     topic comes up (and still probed, §4);
   - **example**: a worked exam example, with ★ (`.star`) for the priority list;
   - and the canon's: **slide** (the slide's printed words, quoted: the exam's language), **connect** (the same
     structure in another course or his own work), **tryit** (before a payoff), **recall** (the section's deck, §5e).

   Every subsection opens with a sources line (`::: src`) linking its slides (`doc_read`'s `url`, at the page) and
   its book sections (`book_search`'s `url`). Up front: the box legend and a table of the lecture decks with their
   Paperless links. At the end: the dictionary (this course ↔ the others ↔ what it means) and Check yourself
   (confidence first). Weave in his `open_mistakes` as trap boxes where the concept appears, even from an earlier
   exam.

   Add figures where a picture carries the idea (`figs.py`, house style).
2. **Solutions** (`solutions.md`): the same example blocks in lecture order, then the number-swap drills (when §3
   calls for them), then textbook practice problems with answers. A preface says where slide and book disagree (§2).
3. **Cram Sheet** (`cram.md`): §5a, with any drills pulled in from `drills.md`.
4. **Formula Sheet Explained** (`formula.md`, only when `sheet: provided`): the provided sheet line by line, in its
   order. For each line: what it
   means, units, where it comes from, when to use it, its trap, and an example. Flag the audit's errors in place
   (§3). End with "not on the sheet": what the problems needed that it lacks.

Write each worked example once in `examples.md` (`<!-- EX:id -->` … `<!-- END -->`) and include it with `{{EX:id}}`
in both the guide and the solutions, so the two can't drift. Drills go in their own file, included with
`{{FILE:drills.md}}`.

Then build, check, and print:
- `build.py <src> <out> --prefix <COURSE>_<Exam>` strips pandoc's CSS and every MathJax/polyfill `<script src>` and
  fails if any remain. It inlines the fonts and MathJax, embeds the figures, and writes the cram sheet's Artifact
  variant.
- `shot.py` on each page at 375 and 1300 px: no MathJax errors, no leaked `$`, nothing scrolling sideways. Fix and
  rebuild until it exits 0.
- `topdf.py` for the review guide and the cram sheet: Letter with a 1.45in right margin for iPad notes.

Pandoc gotchas:
- `= $ m/s` is not math, because a closing `$` can't follow a space. Write `= \text{m/s}$`.
- Math is `$…$` in the markdown. `\(…\)` isn't math to pandoc here: it prints as parentheses.
- A pipe table's column widths come from the dash counts in its separator row.
- A box's `label="…"` is plain text: a link in it prints its whole URL and pushes the page sideways at 375 px.

### c. Worked solutions (LaTeX)

LaTeX → PDF (`examples/math309-worked-solutions.tex`), written to the document canon (§5b), with the house boxes
and the `\why{}` reason column from `mnemosyne-guide/preamble.tex`. For every practice and review problem:
- the solution with each step's reason, and a check (substitute back, a second method, a limit);
- an **Answer** box;
- a **Geometric/physical picture** box where one helps;
- an **Exam tip** box for the trap.

Add a master answer grid for multiple-choice exams, and mark every disagreement with a key.

### d. His own formula sheet (only when `rules.sheet` is `own`)

Dense LaTeX in columns (`examples/nuen201-formula-sheet.tex`), sized to the room's rule (NUEN 201: one A4, two
sides). Spend the space on what he can't regenerate under pressure:
- what failed in the probes, and weak cards;
- sign and frame conventions;
- tables of values;
- the step templates for predicted questions;
- the checks.

Leave out what he holds as probed hooks: the sheet is for the gaps. Build it with him: draft it, then he cuts, adds,
and reorders. Writing it is part of studying, and it's his sheet. Compile with MiKTeX on the laptop
(`pdflatex`, or `xelatex` for Unicode). Check the page count against the rule, and tighten until it fits.

### Files

- **Where:** `~/Downloads`, where he keeps them now. On Windows, the session needs that folder granted first:
  request it, and the app asks him. Write the finished files there, and publish the cram sheet as a private Artifact
  (the `_artifact.html` variant from the HTML set).
- **Names:** `<COURSE>_<Exam>_Cram_Sheet.html` (and `.pdf` in the HTML set), `<COURSE>_<Exam>_Review_Guide.html` and
  `.pdf`, `<COURSE>_<Exam>_Solutions.html`, `<COURSE>_<Exam>_Formula_Sheet_Explained.html`;
  `<COURSE>_<Exam>_Worked_Solutions.tex` and its `.pdf`, and `<COURSE>_<Exam>_Formula_Sheet.tex` and its `.pdf`
  (e.g. `PHYS221_Exam2_Cram_Sheet.html`). The combined `<COURSE>_<Exam>_Study_Set.pdf` is what goes to Paperless
  (§5f).
- **Math:** MathJax `\( \)` and `\[ \]` in hand-written HTML, never `$…$`. In the HTML set's markdown, pandoc's
  `$…$` and `$$…$$` are the source; pandoc writes `\( \)`, and `shot.py` catches any `$` that leaks.
- **MathJax output is SVG** (`mathjax@3.2.2/es5/tex-svg.js`, `svg: {fontCache: "global"}`), never `tex-chtml`.
  CHTML loads its fonts from jsdelivr, and an Artifact's CSP allows fonts only from Google Fonts, so the published
  page falls back to text fonts and fractions, roots, and matrices come apart. The file looks fine when opened
  locally, so a local check can miss it. In hand-written HTML, escape `<` in math as `&lt;`.

### e. Section decks: read, then recall (every exam; Aman, 2026-11-13)

The review guide's sections and his Anki cards come as pairs. Each guide section ends in a **Recall** box that names
its deck, and he works the deck right after reading the section. The study loop is: read section N, do deck N (new
cards plus whatever is fading), work the section's problems cold, then move to N+1.

- **The decks** are filtered subdecks under the exam's deck: `~Exam::<COURSE>-<Exam>::<n> <name>`. The exam's own
  deck becomes a normal parent. Tapping it gives the general session across all sections, and each child gives a
  targeted one. Define the sections under `exam_sections:` in `config/budget.yaml`, keyed by the exam's deck name,
  with one `{name, search}` per guide section, in guide order. Search by lecture tag
  (`tag:course::<course>::lNN*`), narrowed by `topic::` tags when one lecture spans two sections. A card goes to
  the first section that matches, so a section matching everything left in a lecture can follow a narrower one.
  Whatever no section matches lands in an automatic `<n> Other`.
- **Size them by count:** run `mnemosyne_search_cards` on each section's search before choosing. Aim for 10–40
  cards a section; a lecture under ~30 cards is one section.
- **Coverage: the guide teaches every card its decks hold** (Aman, 2026-11-16). Sections are cut by tags, so every
  exam card lands in some deck whether or not the guide mentions it, and a recall deck that springs untaught cards
  on him breaks read-then-recall. Once the set is filed (§5f), list each deck's whole membership:
  ```bash
  uv run scripts/guide.py coverage docs/exam-prep/<course>-<exam>
  ```
  For every card, it must be taught in its section or an earlier one. Otherwise, in this order of preference:
  1. **Teach it** where it belongs: a sentence or a box in that section (a fact, a limit, a contrast).
  2. **Move it** when its tags put it in a section *before* the one that teaches it: exclude it from the earlier
     section's search with `-nid:…` so it falls to the next match. Config only; never retag his cards for this.
  3. **Send it last** when the guide doesn't teach it at all: list it under the exam's `untaught: [note ids]`. It
     skips every named section and lands in the last deck, `<n> Other`. **No exam card is ever left out** (Aman,
     2026-11-16: "at least I'll learn them"): every card of the exam's lectures is in some section deck, and the
     ones he hasn't read come after the ones he has (the parent's mixed session takes new cards deck by deck in
     list order under Anki's default gather order, so Other comes last). Say in the guide's closing pages that
     Other holds the exam's cards the guide didn't cover.

  Every card the reading leans on from **outside** the exam's lectures (a weak foundation from an earlier exam or
  another course: cross products, Gauss's law, the force law carded in a lab course) goes in that section's
  `hooks: [note ids]`. A hook joins the section while it's new or below the exam's recall threshold, so it's
  recalled right after the reading that uses it. Say in the recall box what the deck brings in. Rerun `coverage`
  after changing the searches, and deploy before 04:15.
- **`uncap`:** the parent is a normal deck with a preset of its own (PHYS 207 Exam III's got Reservoir: 0 new / 40 reviews),
  which caps a parent session; the sections have no cap. `uncap: true` lifts it every day at 04:15, today-only. It's
  outside invariant 9's standing caps, so ask him per exam before setting it. Check with `anki_deck_options_get`.
- **When they appear:** the 04:15 job builds them, from the exam's window (T−10). The first build replaces the old
  single deck. After the exam the sections are removed and the empty parent stays; he can delete it on Desktop.
  Publishing the exam set (§5f) builds them at once, by his standing OK (2026-11-16). Any other build sooner
  (`POST /exams/decks`) is a write outside 04:15, so it needs his OK in the session.
- **Commit** the `exam_sections` entry with the guide, and deploy it (`docs/deploy.md`) before the next 04:15.

### f. File the set, and card what it teaches (the guide way; Aman, 2026-11-16)

An exam set is a guide (`mnemosyne-guide`) whose sections are the exam's section decks. Do this after §5e, with the
set built and checked:

1. **One PDF** of the whole set, in reading order, with each part's bookmarks kept:
   ```bash
   uv run scripts/combine_pdfs.py ~/Downloads/<COURSE>_<Exam>_Study_Set.pdf "Review Guide=…_Review_Guide.pdf" \
     "Solutions=…_Solutions.pdf" "Formula Sheet Explained=…" "Cram Sheet=…_Cram_Sheet.pdf" --find "<a box title>"
   ```
   It prints every heading's page, and `--find` the page of any box (a card's page).
2. **The manifest**, `docs/exam-prep/<course>-<exam>/guide.yaml`: `slug`, `title`, `deck` (`<COURSE>-<Exam>`),
   `exam: "~Exam::<COURSE>-<Exam>"`, `courses`, `paperless_tags`, `until:` the exam's date, and one section per
   guide section with its `page` in the combined PDF and its name exactly as in `exam_sections`. With `exam:`, no
   `~Guide` decks are built: the exam's own sections are the decks.
3. **New cards**, `cards.json`, for what the set teaches and no card holds: anchors, a derivation's key move, a
   connection, a trap the past exams set. Search first. `Source: "<COURSE>-<Exam> guide p. <n>, §<x.y> <heading>"`,
   `SourceLink: "{doc}"`, and the **lecture tag** of the section it belongs to (that's how it joins the exam's
   section deck; a cross-course card with a bare course tag joins none) plus `src::guide::<slug>::s<n>`. Keep it
   small this close to an exam: every card is one more new card in his decks.
4. **Publish and propose:**
   ```bash
   uv run scripts/guide.py publish docs/exam-prep/<course>-<exam> --pdf ~/Downloads/<COURSE>_<Exam>_Study_Set.pdf
   uv run scripts/guide.py cards docs/exam-prep/<course>-<exam>
   ```
   It's filed as type Guide, correspondent Claude, tagged `ai-generated` and `mnemosyne-guide` with the course and
   semester tags. Publishing a rebuilt set again replaces it in place, and the cards follow to the new copy.
   **Publishing also rebuilds the exam's section decks at once** (Aman, 2026-11-16: "so I can start immediately"),
   as does `scripts/guide.py decks`; no separate OK is needed for that.
   When pages move after cards are proposed, reject only the moved cards and propose **only those** again (a
   cards.json holding just them): re-sending the unchanged ones makes twins that dedupe flags against the waiting
   drafts, with no Merge button, since there's no Anki note to merge into.
   Reject only clear repeats that dedupe flags as `dedupe_duplicate`, with a note naming the card; the rest wait for
   him on /review.

### g. File the sheets on their own: the study zone's buttons (Aman, 2026-12-02)

/study shows, for every course with an exam ahead, a **Formula sheet** button (the sheet the room hands out; where
the course allows his own, **Your sheet**) and a **Cram sheet** button, plus every study material by role. They
come from Paperless, found by rules (`src/mnemosyne/materials.py`), so a sheet only appears once it's filed as a
**study material**: a document with the `Study` custom field (its role) and `Exam` field. Inside the combined study
set (§5f) a sheet is only a section, so file each sheet as its own PDF as well:

```bash
uv run scripts/study_file.py file ~/Downloads/<COURSE>_<Exam>_Cram_Sheet.pdf --course <COURSE> --role cram-sheet   --exam "<Exam>" --title "<COURSE with space> <Exam> Cram Sheet" --ai
uv run scripts/study_file.py file <his sheet>.pdf --course <COURSE> --role cheat-sheet --exam Final --title "… Cheat Sheet" --ai
uv run scripts/study_file.py file <the provided sheet>.pdf --course <COURSE> --role formula-sheet --exam "Exam II" --title "… Formula Sheet"
uv run scripts/study_file.py file …_Formula_Sheet_Explained.pdf --course <COURSE> --role reference --exam … --title "… Formula Sheet Explained" --ai
uv run scripts/study_file.py list --course <COURSE>        # what the page shows: the sheet, the cram, the rest by role
```

- **Roles:** `formula-sheet` (handed out in the room), `cheat-sheet` (his own carry-in), `cram-sheet` (a last look),
  `study-set`, `practice`, `key`, `review` (a professor's), `reference` (anything else to keep at hand). Exams are
  named the way the calendar's are: "Exam I", "Exam II", "Final". `--ai` when you wrote it (tags `ai-generated`,
  correspondent Claude); leave it off for the professor's documents and his own.
- **Titles:** `<COURSE> <Exam> <what>`, e.g. "PHYS 207 Final Formula Sheet". Filing the same course, role, exam,
  and title again makes the PDF a **new version** of that document: its id, fields, and links stay. That's how a
  rebuilt cram sheet or an edited cheat sheet updates in place. Use `--new` only for a genuinely separate document.
- **His edits:** when he edits a sheet's LaTeX himself, he recompiles and runs
  `uv run scripts/study_file.py version <doc> <pdf>`, or presses Upload new version on the document in Paperless.
- **Already in Paperless** but not marked (a sheet he filed by hand, an old Reference document):
  `uv run scripts/study_file.py mark <doc> --role formula-sheet --exam "Exam III"`. A title like "… Formula Sheet",
  "… Cram Sheet", or "… Practice Exam KEY" on a Reference, Exam, or Assignment document is found even unmarked; the
  field only makes it certain.
- Filed as type Reference, which the lecture poller never cards. Never file a sheet as Exam: the poller would read
  it as a returned exam.

## 6. Close the loop

- **Gaps a card would fix** (a fact he lacked, a trap he fell into): the set's own cards go out in §5f; others,
  offer through `mnemosyne-cards`. They wait for his review like any other. Don't card the whole cram sheet. Cards
  come from what he now understands.
- **Questions he asks:** log them with `mnemosyne_log_question`.
- **His exam deck:** remind him that `~Exam::<COURSE>-<Exam>` is building, and how its sections pair with the guide
  (§5e). Point him to the parent for a mixed session and to a section after reading it.
- **The final message** names what's still open: lectures whose probes were skipped (offer to card them), uploads
  to file in Paperless, lectures the map lacked that aren't on it yet, and the provided sheet's errors.
- **After the exam:** he uploads the graded copy to Paperless (type Exam), and its debrief puts the score next to
  this session's probes and readiness. If the probes passed and the exam still went badly, the probes were too
  easy; say so next time.

## 7. Plan the sessions: study blocks (the study zone; Aman, 2026-12-02)

When he asks for a plan ("when do I study this", "make me a schedule"), the plan is **study blocks on the shared
Helios calendar** (never a connector's primary calendar; memory: calendar-helios-default). /study reads them every
few minutes and turns each one into a focus session with the right materials in reach, so write them for that:

- **Title:** `<COURSE with space> · <what>`, e.g. "PHYS 207 · Past Final F25, timed". The course in the title is how
  the page colours the block and attaches the course's Formula sheet and Cram buttons; a block without one is
  treated as a break or an errand.
- **Description:** what to do, concretely, in a line or three (which problems, timed or not, what to check), then
  the exact documents as **Paperless preview links**, at the page, one per line under `Open:` as
  `· <what>: <url>#page=12` ("· Drill A: …", "· F25 solutions: …"). Each becomes a button on the block and in focus
  mode, named by its `<what>`. Take the URLs and pages from the study materials list (`uv run scripts/study_file.py
  list` in Claude Code; the `mnemosyne_study` tool in any chat): each material's `jump` and `outline` give the page
  every section, solutions part, and cram sheet starts on. Never from memory. If the sheet or a set the block needs
  isn't listed, file it first (§5g). The sheet and cram buttons come with the course in the title; don't link them
  again unless at a page.
- **Cards:** every block that studies material also says which Anki decks it ends in (Aman, 2026-12-02: "I should
  see when and what to do"), under a `Cards (<when>):` line, one deck per line by its full Anki name:
  `· ~Exam::MATH309-Final-Exam::1 Separation of variables`, optionally `— <a word on how>` after it. Use the
  section decks that pair with the block's guide sections (§5e), and the exam's own deck (`~Exam::<COURSE>-<Exam>`:
  every section mixed) for timed runs and the night before. /study shows each as a tile with what it holds right
  now (due, new) and lists them under the block's title. A course with no section decks gets its exam deck with a
  time box ("— 15 min"). Every block of a plan carries one, so no deck goes unscheduled before its exam.
  End with `(Claude study block: move or change freely.)`.
- **Everything the set suggests is a block** (Aman, 2026-12-02): office hours worth going to, a Dry Run due date,
  printing the sheet, approving the set's cards on /review, a probe session with Claude, an email to the instructor.
  Fold a small one into the block it belongs to (a line in its description); give a real one its own block. A
  STATUS.md "Open" item that he must do and that isn't on the calendar is a plan with a hole in it.
- **Sizing:** 50–100 minute blocks with the exam's own pace (config/study.yaml `pace`), the hardest work in his
  best hours, a timed practice exam in full length at least once before each exam.
- **The season's overlay** is `config/study.yaml`: what each final needs (from the grade audit), the room, the carry-in
  list, and the two or three habits his debriefs say cost him points. Update it when grades post or a debrief
  finds a new habit. Nothing else needs listing there: sheets and sets come from Paperless.
- **When a plan slips:** /study logs every focus session (minutes, done or partly, a practice score), every skipped
  block, and every miss he types. Read the log (the Ledger's `study_log`) before reshuffling, and move blocks rather
  than stacking them.
