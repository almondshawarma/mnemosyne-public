---
name: mnemosyne-curriculum
description: Build Aman a self-paced course on any topic, or augment a school course he's taking with what his future work needs. The steps are to onboard the sources he names and find a free gold-standard course (MIT OCW, EPFL, edX) to work through, then break it into units with dated weeks, fill the gaps with a mnemosyne guide, and add a card deck. Each unit becomes an Obsidian note in his class and lecture structure, every unit gets a Todoist task he can tick from inside Obsidian, and his confidence and Fermi estimates are logged in metis. Asynchronous by default; back-scheduled to a date when he gives one. Use when he says "make me a curriculum", "a course on X", "I want to learn X properly", "structure this reading list", "learn X from scratch", "set up a workspace to learn X", "augment my <course> with", "what should I learn alongside <course>", or hands over a topic with a few sources and wants a plan to work through.
---

# mnemosyne-curriculum

A curriculum turns "I want to know X" into a dated sequence of units he can work through alone, and every part of
it lives in a tool he already uses:

| Where | What |
|---|---|
| **Calibre / Paperless** | the sources, onboarded and tagged with the course code (`mnemosyne-sources`) |
| **a free gold-standard course** | the lectures: MIT OCW, EPFL, edX, a university's open notes |
| **a companion guide** | the gaps the sources leave, written and filed by `mnemosyne-guide`, with `~Guide::<Deck>` |
| **Anki** | the guide's section decks, holding his existing cards plus the new ones (proposed, never written) |
| **Obsidian** | a class hub and one note per unit, self-contained: he never needs the chat |
| **Todoist** | one dated task per unit under a labelled parent; the hub shows them through the Todoist plugin |
| **metis** | his confidences and Fermi estimates, as rows in `state/CALIBRATION.csv` |

The first one is **FUSN 101, *Fusion Energy Fundamentals*** (2026-12-04): `docs/curricula/fusn-101/`, guide
`docs/guides/fusion-fundamentals/`. Copy its shape; its files are the templates.

## Two modes

- **Standalone** (the default): a topic with no school course. He gets a course code of his own (`FUSN 101`),
  a new hub, and an asynchronous schedule.
- **Augment**: a course he's taking (NUEN 201, PHYS 221, …). The school course is the spine; the curriculum
  adds what his goals need beyond the syllabus (his Hyperion self-model's goals: diagnostics, estimation, fusion,
  instruments).
  - The school course's code and hub stay; nothing new competes with them.
  - Add one note, `<COURSE> Beyond the Syllabus`, beside the hub, plus one unit note per added topic, each tied to
    the lecture it extends. Never write inside his lecture notes.
  - Dates follow the course: an added unit is due the Sunday after the lecture it extends.
  - Exams come first. Check `exam_status`: no added unit is due in the 7 days before an exam, and the exam's prep
    (`mnemosyne-exam`) takes the slot instead.

Either mode runs to a **deadline** when he gives one ("before an interview", "by June"): back-schedule from
the date, cut units rather than cram them, and say which you cut.

## 0. Grade it, then the need and the check

A curriculum is **tier 1** (metis D-025, the `engineering-design` skill): he'll rely on it for months. Open with
the design header. Ask him for the **need** (who needs what, and why: not "a course on X") and the **acceptance
check** (how he'll know it worked, with numbers). If he says "you draft", or he's busy (finals), draft both
yourself and mark them **"drafted by Claude, not yet reviewed by Aman"** in the hub. FUSN 101's check is a good
default:
1. the guide deck's 30-day retention is at least 90%;
2. he recalls 80% of the numbers-to-own within 10%;
3. Fermi mean |log₁₀| ≤ 0.3, and a Brier score ≤ 0.2 on the course's CALIBRATION rows;
4. an outside check: a professor or a practitioner reads his capstone brief and calls it right.

## 1. Scope: what he wants, what he holds

- **His goals and level.** Read the Hyperion self-model (in context, or `hyperion_self_model`). Read
  `mnemosyne_learner_profile` for the topic.
- **What he already holds.** Search his cards for the topic, **every subtag included**. FUSN 101's first pass
  searched `topic::plasma` and missed `plasma::heating`. Use `tag:topic::<domain>*`, then the key terms. Those cards
  go into the guide's sections (`notes`), not into new cards.
- **His calendar.** `agenda`, `deadlines` and `exam_status` for the span: finals, breaks, paper deadlines, travel. Put buffer weeks on the heavy ones.

## 2. Sources: onboard first

Use `mnemosyne-sources` for every book and document: official free copies only, filed in Calibre (long, sectioned
references) or Paperless (papers, short documents), read by section, tagged, shelved, and watched.

- **Tag everything with the course code** in Paperless (`FUSN-101`): a new tag, created on first use. The vault
  stubs then link to the hub.
- Never buy anything. Never fetch from mirrors of paid standards. Never create accounts for him: an account a
  course needs becomes his Todoist task.
- A reading list that already exists (`docs/sources/*.md`) stays the catalogue. The curriculum orders it; it doesn't
  replace it. Its tracks become subtasks under the course's Todoist parent, labelled with the course.

## 3. The gold-standard course

Find **one** free course that covers the spine, with lectures and problems, at his level (upper undergraduate,
with E&M, ODEs and modern physics behind him). Look at MIT OCW first, then EPFL/edX, then a university's own open
notes. For each candidate, check that it's free, complete (lectures *and* problems), current, and that its outline
matches the topic.

- **Verify the outline from the course's own page.** If you can't see module or week numbers, cite **topics**
  ("EPFL Part 1: single-particle motion"), never a number you haven't read.
- Pair it with his books: one introductory (Chen), one deeper (Hutchinson's notes), one reference (IAEA).

## 4. The course code

The code is the join key across every tool, so pick it once:

| Tool | Form | FUSN 101 |
|---|---|---|
| Paperless tag | `CODE-NNN` | `FUSN-101` |
| Obsidian | the hub's filename ends `(CODE NNN)`, the folder is the course title, and units are tagged `CODE-NNN` | `Fusion Energy Fundamentals (FUSN 101).md` |
| Todoist | a lowercase label | `fusn-101` |
| the guide | `paperless_tags: [..., CODE-NNN]`, `courses: []` | |
| metis CALIBRATION | item prefix | `fusn-101/U03:cold2` |

**Never in Anki.** Self-study cards go in the Core deck with `topic::` tags. The course reaches Anki only through
its guide's `~Guide::<Deck>` filtered decks. In augment mode, the school course's own code and Anki tags apply as
usual.

## 5. Units

Plan 8–15 units at about 4 hours each. Every unit note has the same seven parts, in this order:

1. **Cold check.** Three questions answered *before* reading, each with a confidence (0–100), logged as `quiz` rows.
   The answers sit folded.
2. **Read and watch.** The course topic, then the book sections, each linked to its page. Use Calibre-Web
   `http://<obelisk>:8083/read/<id>/pdf#page=<pdf page>` and Paperless `…/documents/<id>/details`, plus the
   guide section at its page. Get section → PDF page from `mnemosyne_books book=<key>`: the outline's `page` is the
   PDF page.
3. **Numbers to own.** A table of quantity, value, and where it comes from.
4. **One problem** in Pólya's four phases (understand, plan, carry out, look back), solution folded. The look-back
   ties it to a later unit.
5. **A Fermi set.** Five problems in 8 minutes, in metis's format: confidence that the truth is within ×3, a
   `fermi` row, scored |log₁₀(est/truth)|. Every truth is sourced.
6. **Explain it back** twice: to the public (one minute, no jargon) and to a professor (precise, with numbers).
7. **Recall.** The unit's guide deck, or a tag search where no section covers it.

Then *Done when* checkboxes, and the Lecture Template's empty `# Notes`, `## Key Concepts` and `# Summary` for him.
Order the units by dependency, put his own goal topics (diagnostics, for him) where they can use what came before,
and end with a capstone: explain it three ways, run the acceptance check, and one recombination question nobody
handed him.

## 6. Numbers: compute them first

Every number in a unit note is printed by a script or read off a cited page. **LLM output is never the source of
a number.**

- `docs/guides/<slug>/checks.py` holds the guide's numbers. `docs/curricula/<slug>/checks.py` holds the rest. Both
  use `scipy.constants` for CODATA, the verify gate for `data/anchors.yaml`, and print every value with an assert
  on what the notes quote.
- Write the script before the notes. When a number in your head disagrees with the script, the script wins; then
  find out why.
- **A minimum read off a table** lands on a table knot (FUSN's triple product "minimum" was the 10 keV knot): assert
  the flatness, not the location.
- **Label each number's basis.** "Per GW of fusion" is not "per GWe". A circular-torus wall load (0.82 MW/m²) is not
  the design's value (0.57).
- Numbers a unit needs that no source states (a Bohm time, an interferometer phase) are computed from stated
  formulas, with the formula's page cited.

## 7. Gaps: the companion guide

What the course and books leave thin (FUSN's: energy and fuel numbers, the power balance in one place, machines
compared, exhaust, the fuel cycle) becomes a guide, written with `mnemosyne-guide` and its document canon.

- `deck: <Short>`, `courses: []` in standalone mode, `paperless_tags` with the course code, and
  `active_days` covering the schedule plus 2 weeks.
- `notes`: each existing card in the first section that teaches it.
- cards.json validated before proposing: `Schema.problems`, `tag_problems`, unique prompts, every `checks` entry
  through the verify gate.
- Publish with `scripts/guide.py publish <dir> --pdf <pdf>`, then `guide.py cards <dir>`. Changing `notes` later
  needs only `guide.py publish <dir>`.
- Write `STATUS.md` in the guide's folder.

## 8. Obsidian

Copy `docs/curricula/fusn-101/build_vault.py` to `docs/curricula/<slug>/` and replace its data.

- **Where.** Standalone: `Main Notes/School/Other/<Title>/`. Augment: beside the school course's hub. Look at a
  sibling (`MIT 8.701`) and the templates in `Meta/Templates/` first.
- **The hub** has the Class Template's sections: 🎓 Course Overview, 📑 Resources, 🧑‍🏫 Lectures (dataview), 📒All
  Notes, 📄 Source Documents (the Paperless dataview), 🔗 Connections. Add the need and check, *How to work a unit*,
  the schedule table, and the Todoist block:
  ````
  ```todoist
  filter: "@<label>"
  groupBy: project
  show:
  - due
  - project
  ```
  ````
- **Units**: one folder per unit, `<CODE> Unn - <Title>/<same>.md`, Lecture Template frontmatter (`tags: [lecture,
  school, CODE-NNN, ai-generated]`, `course: "[[<hub>|CODE]]"`, `date:` = due).
- **AI frontmatter** on every note: `source: helios-ai`, `model:`, `generated:`, `ai: open`.
- **Generated text sits between `<!-- mnemosyne:start -->` and `<!-- mnemosyne:end -->`.** A re-run replaces only
  that block and keeps his frontmatter and notes. Run it twice: the second run must report every note unchanged.
- **Self-contained**: no "see the chat", no repo paths he'd need to open. Links go to Calibre-Web, Paperless,
  Anki deck names, and other notes.
- **Daily Notes are private.** Never read or write them, not even to learn a syntax.

## 9. Todoist

- A `<label>` label (`add-labels`), and a parent task in the right project. Reuse a reading-list task if one
  exists: rename it, relabel it, clear its due date, and set `deadlineDate` to the capstone.
- One subtask per unit: `Unn · <Title>`, the due date, the label, and a description with the note's
  `obsidian://open?vault=Helios&file=<url-encoded path without .md>` link, its guide section and its deck.
- Buffer weeks are tasks too. So is anything only he can do (an account, an application), dated before the unit
  that needs it.
- The reading list's track subtasks get the label, undated, and stay where they are.

## 10. Verify and ship

Against the acceptance check's *setup*: the outcome is months away.
- `checks.py` scripts pass; `ruff check` passes on `docs/curricula/<slug>/`.
- `build_vault.py` twice: created, then unchanged. Read one unit note through.
- The Todoist parent has the units with their dates (`fetch-object` with children).
- The guide is filed, its decks are built (`guide.py decks`), and its cards are on /review.
- Commit `docs/curricula/<slug>/`, the guide's folder, and any config you touched (only your files: another
  session may have work in the tree), then push. Deploy only if `src/` or `config/` changed, and tell him what
  changed on the Obelisk.

## Gotchas

- Bash heredocs eat backslashes. Write scripts with the Write tool, then run them.
- `check_tex.py` on Windows needs `PYTHONIOENCODING=utf-8`.
- IAEA *Fusion Physics* and Hutchinson have a garbled math layer. Take equations from page images
  (`mnemosyne_book_read … images=yes`), never from the text.
- A card or note number you quote in a hub (his ~95 plasma cards) comes from a search you ran, dated.
- Don't add `principle::` tags or touch card-canon rules or metis tracks from here; those have their own sessions.
