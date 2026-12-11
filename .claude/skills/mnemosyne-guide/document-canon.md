# The document canon

How every document mnemosyne writes for Aman to *understand* something is written: a guide (this skill), the
exam set's Review Guide and Worked Solutions (`mnemosyne-exam` §5b–c), and the tutor's lecture primers. Distilled
from the QM ↔ linear algebra guide (`examples/nuen201-math309-bridge-guide.tex`, 42 pp.), which Aman rated the
best he'd been given. Each rule says where it came from: his instruction, his correction, or what worked.

The card canon (`mnemosyne-cards`) says how to card. This says how to teach. Neither repeats the other.

## 1. Sources, in his order (his instruction)

1. **His lecture notes and slides.** The professor's wording; definitions quoted near-verbatim.
2. **His cards he has reviewed** (`-is:new`): the building blocks he holds. Cite any of them, by prompt:
   `\card{Expansion of v in an orthonormal basis}`. Early in a semester nothing is mature, and the seen cards are
   still what he'll recognize. (The exam skill's hooks are stricter, because there a card has to carry a step.)
3. **His course textbooks** (`mnemosyne-books`): Leon, Serway, Haberman…, in the book's notation, with pages.
4. **His cards he hasn't reviewed yet.**
5. **Anything else** (general knowledge, the web), only where 1–4 don't cover it, and labeled as such.

**Pull the freshest lecture.** Before writing, check `recent_documents` / the pack for the latest annotated copy of
each lecture in scope, and re-read it if it changed. (The chat attachment was the blank deck; his annotated L17 was
filed as doc 572 mid-session.)

**The lecturer comes from config** (`config/courses.yaml` `lecturer:`, returned as `lecturer` by
`mnemosyne_doc_read` and the exam pack), never from Paperless's correspondent: MATH 309's PDE notes were filed under
the wrong person, and doc 467 has a 2010 date.

## 2. Attribution (his correction)

- **Printed ≠ ink.** "Don't take all of my own writing as what she said, it was mostly just me stumbling around."
  A professor or slide box holds only what's printed (the text layer, or the printed region of the page image).
- **His ink is his.** It appears only as an `asked` box ("Your margin question"): answer it, and correct it
  gently when it's wrong (his heat-equation analogy had κ on the wrong side).
- **Self-labels win.** A page he marks "most of this is my own scribbling" is all his.

## 3. Teaching

- **Physics starts from the experiment the instructor showed**, in its most basic form, worked number by number
  (photoelectric → \(E=hf\); Compton and \(E^2=(pc)^2+(mc^2)^2\) → \(p=h/\lambda\); Davisson–Germer:
  \(\lambda=h/\sqrt{2meV}=0.167\) nm vs \(d\sin50^\circ=0.165\) nm). Then climb.
- **A road up front:** one figure (TikZ) of experiment → concept → structure → result, the whole climb at a glance.
- **Every step shown, every step's reason named.** "Show every step so I can follow along, even the simplest
  algebra (\(E=hf=(h/2\pi)\cdot2\pi f=\hbar\omega\))." In LaTeX, `align*` with the gray reason column `\why{}`:
  `(substitute E = hf from (1))`, `(i² = −1)`, `(integration by parts, u = φ*, dv = ψ′dx)`. No line combines two
  moves without naming both.
- **Slide by slide, nothing waved away** (his correction: "be MORE explicit, no handwaving, rigorous but also
  intuitive"). For a lecture being taught: go through the slides in order, quote each slide's printed content in a
  `slide` box, then list what it assumes silently and prove or repair each. The patterns:
  - unstated case splits (\(k^2=2mE/\hbar^2\) assumes \(E>0\): do \(E<0\), \(E=0\), \(E>0\));
  - "in general the solution is…": justify it (a kernel, its dimension, an independent set of that size: a basis);
  - "hence both sides equal a constant": give the fix-\(t_0\) argument;
  - constants assumed real: show why;
  - rules stated without their condition ("\(d\psi/dx\) continuous" holds only where \(U\) is finite, and the
    slide's own box breaks it);
  - "comes from nowhere": give the constraints that pin it down, and say honestly that it's a postulate;
  - slide typos (\(\partial^2x\) for \(\partial x^2\), \(\partial\) after separation): flag them in a `trap` box.
- **Rigor gets intuition every time**, in its own sentence or box: "a discontinuous ψ is a particle with infinite
  kinetic energy, because \(\langle K\rangle=\frac{\hbar^2}{2m}\int|\psi'|^2\)."
- **Quote the professor for math facts.** Every definition or theorem he could be examined on goes in a `prof`
  box quoted from the notes (Def. 5.4.1, verbatim), intuition after it in a separate box, so the document's
  language is the exam paper's.

## 4. Connections

- **Connection boxes** say what a structure means across courses: Hermitian ⇒ real outcomes; complex scalars ⇒
  \(d/dx\) has eigenvectors; the conjugate in the inner product ⇒ \(|\psi|^2\ge0\); unitary ⇒ probability
  conserved; boundary conditions ⇒ quantization; Cauchy–Schwarz ⇒ the uncertainty principle.
- **When two courses solve the same problem, say so side by side** (the PDE notes' \(X''+\lambda X=0\) is the
  particle in a box).
- **End with a dictionary**: a three-column table, course A ↔ course B ↔ what it means.
- **Answer open questions from every course the topic touches**, not only the lectures in scope: search his
  questions by topic (`mnemosyne_search_questions`, every course by default), and answer each where its topic comes
  up.
- **Weave in his graded mistakes** where the concept appears: every `open_mistakes` entry the document touches
  becomes a `trap` box at that spot.
- **Reconcile conventions** wherever two of his sources disagree, in a `trap` box: the inner product's conjugated
  slot (Leon and Wang: linear in the first; physics: conjugates the first), \(P_n\) (degree \(<n\) in Leon), chapter
  numbers between editions (his Serway's Ch. 5 is the slides' Ch. 6), width conventions (\(\Delta k\Delta x=2\pi\)
  null-to-null vs \(\sigma_x\sigma_p\ge\hbar/2\)).

## 5. Retrieval is built in

When there's no live probe session, the document does the testing:
- **`tryit` boxes before each payoff** (expand \(|\Psi|^2\) for a two-state superposition before the Bohr frequency
  is shown);
- **a `recall` box at the end of every section**, naming its deck (`~Guide::<deck>::<n> <name>`): answer the
  section's cards before reading on (SKILL.md, step 6);
- **"Check yourself" at the end**: state your confidence first, answers after.

## 6. Exam awareness, even when it isn't exam prep

If an exam overlapping the topics is within about two weeks (`mnemosyne_exam_status`): tag the facts on its review
sheet with `\exam`, close with an index "document section → review-sheet §", and flag errors on the review sheet.

## 7. Every citation is a link, opened at the page (his request)

- **The tools hand you the link.** Every page `mnemosyne_doc_read` returns has `url` (Paperless's preview at that
  page), every page and hit of `mnemosyne_book_read` / `mnemosyne_book_search` / `mnemosyne_book_problems` has `url`
  (Calibre-Web's reader at that PDF page), and every lecture question from `mnemosyne_search_questions` has `url`
  (its slide). Cite with those; never work out a PDF page from a printed one by hand.
- In LaTeX the preamble's macros take the same parts: Paperless `\pdoc{id}{pdf_page}{label}`, Calibre-Web
  `\bk{calibre_id}{pdf_page}{label}`, with `pdf_page` and `calibre_id` from the tool results. Calibre-Web's reader
  honors `#page` on every device (Aman, 2026-11-15).
- **Note the edition where chapters differ**: book results carry `edition_note` from `config/books.yaml` (his
  Serway numbers QM in 1D as Ch. 5; the NUEN slides cite Ch. 6).
- Papers by DOI; videos only from verified URLs. Cards aren't linkable: cite by prompt.
- **Inside the document, every reference is a link** (Aman, 2026-11-16: "make sure the links are always made"):
  the table of contents goes to each section's page, and every mention of a section ("§4", "see §5.3") goes to
  that section. Every place the document is read gets them:
  - **LaTeX:** `hyperref` with `colorlinks`, `\tableofcontents`, and `\S\ref{…}` for every mention. **Never hardcode
    a section number**; use `\label`/`\ref` (the first build had three wrong ones).
  - **HTML set:** pandoc's contents are links, and `build.py` turns every `§N` in a numbered page into a link to
    that heading. Write mentions as plain `§4.2`; the build does the rest.
  - **The PDF filed in Paperless:** `scripts/combine_pdfs.py` keeps each part's links (the contents page's
    included) and links every `§N` anywhere in the set to the review guide's section. Check the filed PDF's first
    pages have links before publishing: a copy that drops them is a regression.
- **Up front: a box legend and a citation key**, including the edition notes.

## 8. Verification is part of writing

- Symbolic results are checked in code (sympy): normalization, orthogonality, matrix elements
  (\(\langle\psi_1|x|\psi_2\rangle=-16L/9\pi^2\)), commutators, identities. Keep the script beside the source.
- Experimental numbers are recomputed with CODATA (`scipy.constants`), never from memory.
- Compile to zero errors, zero overfull boxes, zero undefined references, and no hardcoded `Section~3`; then look
  at the pages (that caught an almost-empty page, and showed box-title links turning white as they should).
  `scripts/check_tex.py` does all of it: it fails on any of those and renders contact sheets to look at.
- Ship one flattened `.tex` (every `\input` inlined) that compiles standalone, plus the PDF: `check_tex.py` writes
  the flat file and compiles that one, so a pass proves it.

## 9. Honesty markers

- Say where rigor stops ("symmetric vs self-adjoint needs domains; Haberman §5.5 does it properly").
- Label predictions and untested links as such.
- When infrastructure is unknown (a host, a port), ask one question instead of guessing.

## Boxes

The same set in LaTeX (`preamble.tex`) and in the HTML set (`mnemosyne-exam/examples/html-set`):

| box | holds | color |
|---|---|---|
| `prof` | the professor's wording: definitions, theorems, from his lecture notes or review sheet | course A |
| `slide` | a slide's printed content, quoted | course B |
| `book` | a textbook's statement, with its page | gray |
| `connect` | what a structure means across courses | green |
| `asked` | his margin question, answered (and gently corrected) | purple |
| `tryit` | do it before reading on | gold |
| `trap` | a pitfall: notation clash, slide typo, his graded mistake | red |
| `derive` | a derivation, every step with its reason | gray frame |
| `key` | what he carries out of the section | black frame |
| `recall` | the section's deck, answered before the next section | teal |
