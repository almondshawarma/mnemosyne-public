# Figures on cards: the plan (approved and switched on, 2026-11-03)

Engineering courses teach things whose meaning is a picture: what an apparatus is made of, where a part sits in it,
how an experiment is laid out, what a reactor schematic shows. Text cards hold the names ("In a DC machine, what is
the rotor?"), but they can't hold the picture. So this adds two things:

1. **Occlusion cards** (`M-Occlusion`): a figure with one region hidden, asking "name the hidden part", with one card
   per region. This is the main one, for picking an apparatus apart.
2. **Context figures:** a figure on the *back* of an ordinary card, so the answer comes with the picture it's about.

Card media belongs to **P5** (PLAN §10), like video on cards in `docs/video-plan.md`. The note type is a schema change,
so Aman creates it on Desktop (CLAUDE.md invariant 2): `docs/desktop-sessions/2026-11-figures.md`.

## The rule: figures are always extra (Aman, 2026-11-03)

Most cards won't get a picture. Pictures cost storage and upkeep, and a visual card never comes up on a walk. So:

- **An occlusion card is always an addition.** The lecture's text cards are written exactly as before, and the
  occlusion card is written on top of them. A part's name stays an audio card ("In a DC machine, what is the rotor?"),
  and the figure adds "where is it, and what's next to it".
- **They have their own pool.** Occlusion cards come in through their own focus deck,
  `~Focus::Figures`, at a few a day *on top of* the governed total, the way Fresh already does. The walk decks only
  ever take `mode::audio` cards, so walks lose nothing. (Adding the focus deck is a `config/budget.yaml` change for Aman to
  approve. See "Decisions".)
- **Once seen, they're ordinary desk cards.** The focus deck only paces how *new* ones arrive. A seen figure card is
  reviewed when it's due: through `~Focus::Figures::Due` while it's there, and otherwise in its home deck (Now or
  Core) with every other desk card.
- **Exam decks take them in full.** `~Exam::*` builds first at 04:15 and searches by lecture tag with no mode
  filter, so in the exam window, an exam's figure cards come in like its other cards: new ones, and seen ones whose
  recall is low.
- **The gap to close in F6:** a *new* figure card still sitting in Now could also come up as one of Now's ordinary
  new cards and use up Now's share. There are two ways to stop that (Decision 2).
- **A context figure never changes a card's mode.** It goes on the back (`Elaboration`, or `Back Extra`), so the
  card is still an audio card on a walk and shows its picture at the desk. A figure on the *front* would make the card
  visual, so a card that needs one is written as an occlusion card or as an extra visual card. An audio card is never
  converted.
- **Few, and only figures that carry what text can't.** A figure is worth a card when its *layout* is the content:
  parts of an apparatus, an experiment's arrangement, a schematic, the shape of a plot. Decorative photos (L11's
  "A typical DC Machine" exterior, a portrait of Michelson) don't count, and neither does a slide that's really text,
  or a figure an existing text card already covers. As a guide, a lecture gets 0–2 figures, and a figure gets at most 6 hidden
  regions, each one a part the lecture names in its text or that Aman marked.

## Examples from his decks

| Lecture | Slide | What it becomes |
|---|---|---|
| PHYS 217 L11 Practical DC Motors and Generators | 11 (photo: Stator, Rotor, Field winding, Conductor, Commutators; cutaway: Stator magnets, Armature, Windings, Brushes, Commutator, Terminals) | **Occlusion**: the cutaway, 5–6 regions. The photo is the same machine, so it's the cutaway *or* the photo, and never both. |
| PHYS 217 L11 | 4–5 (slip rings vs commutator, with brushes) | **Occlusion**: 3 regions (Brush, Slip rings / Commutator). It's the AC/DC distinction he already holds as text, now with where it sits. |
| PHYS 217 L11 | 16 (series motor and generator circuits; "Armature" and "Stator Winding" callouts) | **Occlusion**: 2 regions. The callouts are real text in the PDF, so their boxes come free. |
| NUEN 201 L03 Michelson–Morley | 8 (interferometer: coherent light source, semi-silvered mirror, two mirrors, light detector) | **Occlusion**: 5 regions, all vector text. His question on the slide ("isn't this the wrong direction?") stays a question, and isn't a region. |
| NUEN 201 L03 | 9 (the apparatus photo and the fringe images) | **Context figure** on the back of "What did Michelson–Morley observe when the apparatus was rotated?" |
| NUEN 201 L09 Photoelectric effect | Lenard's apparatus | **Occlusion** of the tube (cathode, anode, retarding voltage), if the slide labels it. |
| Later: NUEN reactor courses (Lamarsh, in Calibre) | PWR/BWR loop schematics, core maps | **Occlusion** through the readings path. |

## How it works

The model decides *what* (which figure, which labels, what the header says). The geometry comes from the PDF, because
vision models place boxes loosely.

1. **F1: The note type (on Desktop, by Aman, about 5 minutes).** `M-Occlusion` is a copy of Anki's own Image Occlusion type,
   with `Source`, `SourceLink`, and `MnemosyneID` added after the stock fields. That keeps Anki's mask editor working
   on it (Desktop and AnkiMobile go by `originalStockKind`), so Aman can fix a box by hand in Anki if he ever needs to.
   It uses `shared.css` plus mask colors in the cloze blue, with dark mode. `scripts/anki_apply.py notetypes()` builds
   it. It's tested against a fixture collection (`tests/test_migrate.py`), and creating it doesn't change the schema
   time, so it syncs normally (no full sync).
   - The occlusion format is checked against Anki 26.9.3:
     `{{c1::image-occlusion:rect:left=.1:top=.2:width=.3:height=.1:oi=1}}`, with coordinates as fractions of the image
     and `oi=1` for "hide all, guess one".
2. **F2: Finding the figure and its labels (`figures.py`).** From the lecture PDF, with PyMuPDF (already a
   dependency):
   - the figure's box: an embedded image's bounds, a cluster of vector drawings, or a crop the model names by slide;
   - each label's box: text-layer spans inside the figure (slides 16 and L03's 8 have them for free), else OCR on the
     crop for labels drawn into a raster (L11's 11). That adds Tesseract to the api image.
   - **Hide the part, or only the label?** v1 hides the *label* text (with the end of its leader line), which is how
     labeled diagrams are usually drilled. Hiding the part itself on an unlabeled photo needs model-drawn boxes. That comes
     later, and those cards always wait for review.
3. **F3: Generation.** A canon section (`SKILL.md`) with the rules above, and a payload addition: a card can carry
   `figure: {page, crop?, hide: ["Commutator", "Brushes", …], header}`.
   - The pipeline resolves each label against F2's boxes. A label it can't find sends the card to review ("couldn't
     find 'Brushes' on slide 11"), so nothing is guessed.
   - The header names the figure and the course ("DC machine cutaway (PHYS 217 L11): name the hidden part"), so
     canon 5's unique-prompt rule holds across figures.
   - The canon text lands with F3, and no sooner. Without the figure builder, the model would write cards the
     pipeline can't make.
4. **F4: The writer.** It crops the figure and scales it to at most 1200 px on the long side (JPEG or PNG, whichever
   is smaller; about 80–200 KB), then stores it once through `anki_media_store` as `mn_fig_<sha>.jpg`.
   - It builds the `Occlusion` field and upserts by `MnemosyneID`.
   - The same figure with the same labels is the same note, so running it again changes nothing (invariant 4). Context figures
     reuse the same file.
5. **F5: The review page.** It draws the crop with its boxes over it, so Aman can see what each card hides before
   approving. Rejecting a single region comes first, and dragging a box to fix it comes later.
6. **F6: Scheduling and tags.** Occlusion cards are `mode::visual` and keep an ordinary `type::` tag (a part's name
   is a `type::definition`). The note type is what marks them, so searches use `note:M-Occlusion`, with no new tag
   to keep up. They come in through `~Focus::Figures` (above). The leech doctor already skips image-only cards.
7. **F7: Check it on AnkiMobile** (CLAUDE.md): one L11 occlusion card on the iPhone, with the masks drawn, space to
   reveal, and dark mode. How it looks on Desktop doesn't count.

## Photos (Aman, 2026-11-07)

For the Cyclotron Institute lab floor: his own photos (the NIM rack, the 4π counter, the gas cylinder, the tape
cart) and freely licensed Wikimedia Commons ones (CC0, CC BY, CC BY-SA; author, license, and URL in `Source` and
`SourceLink`; never manufacturer or retailer photos). No person is ever carded: a photo with someone in it is cropped or skipped.

- **Upload:** `POST /figures?crop=x0,y0,x1,y1` with the image as the body (with the approve token, so cloud tools can't add
  pictures). The photo is cropped, scaled to 1600 px on its long side, and re-encoded as JPEG, which drops EXIF and its
  GPS. It's kept in `figure_file` (`origin: photo`) as `mn_fig_<sha>.jpg`, the name the card gives.
- **Occlusion on a photo:** a photo has no printed labels to find, so the card gives
  `figure: {"image": "mn_fig_….jpg", "regions": [{"label": "Delay box", "box": [x0, y0, x1, y1]}, …]}`, with boxes as
  fractions of the image, up to 6. The pipeline outlines each part, prints its name as a tag at its top-left corner,
  and hides the tags (`origin: labelled`). The back shows the tag, as a slide's revealed label does. Boxes are drawn
  by Claude, so every one waits on the review page, which draws the masks.
- **A visual ID card:** an M-Basic card with `"image": "mn_fig_….jpg"` and `mode: visual`. The pipeline adds the
  photo under the Front's words, sized inline, so templates don't change. The words stay a distinguishing cue
  (canon 5): "Connector with the white insulator standing proud of the shell (photo)", and never "What is this?".
- **Where they resolve:** `/inbox`, `mnemosyne_propose_cards`, and `/reviews`. A slide figure still needs its
  lecture's Paperless link, so it goes through `/inbox`. `/reviews` now shows one without a draft, so it doesn't make a
  broken one.
- **Writing:** the writer stores every figure file a note shows (an occlusion's Image, a visual card's photo) through
  `anki_media_store` once, before the note.

## Cost

- **Storage:** 0–2 figures a lecture at about 150 KB is under 5 MB a semester.
- **Gateway:** nothing extra, apart from a few more lines of model output per lecture. The geometry is PyMuPDF and OCR,
  run locally.
- **Upkeep:** the pipeline owns the media files, as it does the IPA audio. Check Media keeps anything a note
  references.

## Decisions (Aman approved all three, 2026-11-03)

1. **`~Focus::Figures`** in `config/budget.yaml`: `search: "note:M-Occlusion"`, `new_per_day: 5`,
   on top of the total like Fresh, `recall_below: 0.90`, `due_limit: 40`. Fresh's `added:3` would still take a
   brand-new figure card first, which is fine, since Fresh is also extra.
2. **Keeping new figure cards out of Now's share.** Either they go to the back of the new-card queue when written
   (only `~Focus::Figures` or an exam deck would then reach them first; this needs anki-core to place a new card's
   position, which adds a card without repositioning the existing ones), or they get a home deck of their own (`Figures`,
   with a desktop step for the deck and its preset). I'd take the first, because it keeps each card under its course's deck.
   - **As built:** no anki-core change was needed. The home decks gather new cards in the order they were added
     (P1 repositioned that queue), so a new card is already written behind Now's backlog. `~Focus::Figures` (5 a
     day, `on_top`, right after Fresh) takes them out each morning, long before Now's queue reaches them. A figure
     card that also matches a counted focus (Circuits, Plasma) never comes in as one of that focus's new cards:
     counted focuses' new searches leave out what an on-top focus covers (`schedule/focus.py`).
3. **Back-fill:** card figures for the lectures already carded (L11, NUEN 201 L03, …) once F4 works, or only new
   lectures from then on. I'd back-fill this semester's PHYS 217 and NUEN 201 decks, since their exams are coming up.

## Canon (approved 2026-11-03; it's canon 24 in SKILL.md, which is the version that counts)

> **Figures (M-Occlusion).** Some slides teach a picture: the parts of an apparatus, an experiment's layout, a
> schematic. For those, and only those, add one occlusion card on top of the lecture's text cards. It never replaces
> them. A part's name stays an audio card, and the figure asks where it is and what's next to it.
> - Use one for a labeled figure whose layout is the content. Skip a decorative photo, a slide that's
>   really text, or a figure a text card already covers. A lecture has 0–2. Aman's marks on a figure raise it.
> - `note_type: "M-Occlusion"`, `mode: "visual"`, deck as for the lecture's other cards, and
>   `figure: {"page": <slide's page>, "hide": ["<label as printed>", …]}` with up to 6 labels the lecture names or
>   Aman marked. Never give coordinates: the pipeline finds each label on the slide.
> - `Header`: "<figure> (<course> L<nn>): name the hidden part", unique across figures. `Back Extra`: one line on
>   what the parts do together, when that's worth knowing. Leave `Image` and `Occlusion` out.
> - If the slide has two figures, add `"crop": [x0, y0, x1, y1]` as fractions of the page, around the one you mean.

## Status (2026-11-03)

- **F1** is done: Aman created M-Occlusion on Desktop and synced (2026-11-03; no full sync).
- **F2–F5 are built, tested, and switched on** (`config/figures.yaml`, `enabled: true`, 2026-11-03):
  - **Labels:** they come from the text layer, and from Tesseract on the slide's pictures (L03's interferometer and
    L11's DC machine have their labels drawn in). A label over two or three lines is read as one, and a label
    printed twice (two mirrors) hides both copies on one card.
  - **Saving and writing:** the crop is kept in the Ledger (`figure_file`) until the card is written, then stored
    once through `anki_media_store`.
  - **Review:** every figure card waits for Aman with "check what the masks hide". A label that wasn't found turns
    into a question. The review page draws the numbered masks over the crop. To take a region out, edit the
    Occlusion field. A button for each region comes later.
- **Tried on his slides,** in the api image with Tesseract 5.3.0 (built under a test tag, and not deployed):

  | Slide | Labels found |
  |---|---|
  | L11 slide 11, cutaway | 6 of 6 |
  | L11 slide 16, series circuit | 2 of 2 |
  | NUEN 201 L03 slide 8, interferometer | 3 of 4: both mirrors on one card; "Light Detector" missed |
  | L11 slide 11, photo | 3 of 5: small white callouts on a photo are the hardest |

  A missed label becomes a question on the card, and a box is never guessed. Crops keep side-by-side pictures apart and
  leave out titles and portraits.
- **F6** is done: `~Focus::Figures` in `config/budget.yaml`, canon 24 in SKILL.md.
- **Back-fill (Decision 3), 2026-11-03:** Claude read the 16 carded PHYS 217 and NUEN 201 decks and proposed 7
  figures (24 cards) through `/inbox` with checks. A session's figure cards are resolved from the Paperless document
  in `source.link`, like the pipeline's (`pipeline.session_figures`). All of them wait on the review page.

  | Figure | Hidden |
  |---|---|
  | NUEN 201 L02 slide 20, Michelson–Morley interferometer (L03 tag too) | Coherent Light Source, Semi-silvered mirror, Mirror (×2) |
  | NUEN 201 L07 slide 7, blackbody curve vs the ultraviolet catastrophe | Rayleigh-Jeans Law, Planck Radiation Formula |
  | NUEN 201 L09 slide 11, Compton's apparatus | X-ray source, Graphite target, Rotating crystal, Ionization chamber |
  | NUEN 201 L10 slide 16, Franck–Hertz tube (L11 tag too) | Accelerating grid, Collector, Electrometer, Accelerating voltage, Retarding voltage |
  | NUEN 201 L11 slide 17, hydrogen levels and series | Lyman series, Paschen series |
  | PHYS 217 L11 slide 11, DC machine cutaway (L10 tag too) | Stator Magnets, Armature, Windings, Brushes, Commutator, Terminals |
  | PHYS 217 L11 slide 16, series generator circuit | Armature, Stator Winding |

  Left out on purpose:
  - **Labels the OCR misses:** NUEN 201 L04's line spectra ("Absorption Lines", so the other two are guessable by
    elimination), L10's Rutherford apparatus ("Gold foil", "Zinc sulfide screen"), and "Light Detector" and "Balmer
    series" above (left visible, so they don't raise a question). All are small or boxed text in a raster.
  - **Labels with a second copy:** "Hg" and "Filament" on Franck–Hertz, where the copy would show the answer or
    "Filament supply" would be half masked.
  - **Decorative or trivial figures:** the capacitor diagram, photos of machines, Einstein.
- **F7** is done: Aman checked figure cards on AnkiMobile (2026-11-03), and they render.
- **Why the five labels were missed** (raw Tesseract output, 200/300/400 dpi):
  - **Never read at any resolution:** "Detector" in Michelson–Morley's boxed "Light Detector", and "Absorption" on
    L04's spectra. Sparse mode doesn't segment them, so a higher dpi doesn't help.
  - **Too small at 200 dpi:** "Gold foil" on Rutherford's apparatus is 5-pt type, and it reads at 300 dpi.
  - **Read, but not joined into the label:** "Balmer" and "series" both read at confidence 91–97 inside the
    picture, so it's the rules for joining phrases that fail, and the OCR is fine. "Zinc sulfide screen" is probably the same: its words read,
    and "screen" has no tall letters, so its box is only 3 pt high.
- **The misses fixed (2026-11-03):**
  - **Joining:** a next line's top is now measured as if it were as tall as the line above, so "Balmer / series"
    and "Zinc sulfide / screen" join.
  - **Retry:** a label still missing gets a second look. Each picture is read on its own at 300 dpi, first in sparse
    mode, then in block mode, and the retry only adds labels it finds (`figures.RETRIES`). That reads "Light
    Detector", "Gold foil", and "Absorption".
  - **Checked on the real slides:** all five misses resolve, with masks in place. The 7 proposed figures come out as
    the same files, and a slide with nothing missing never runs the retry. A retry costs about 1 s per slide.
  - **Not done:** drawing a box by hand on the review page, for a word no OCR reads. It waits until a real figure
    needs it.
- **The first day with figure cards on (2026-11-04) made none.** Four lectures were carded (PHYS 207 L12, MATH 309
  L10, PHYS 221 L08, MEEN 221 L29), and none got a figure card. There were two causes:
  - **Re-sent decks:** three were copies of decks already carded, so the model saw only their new or newly marked
    slides (7 of 42, 5 of 20, 7 of 57). A figure on an unchanged slide never reaches it. That's by design for
    re-sent decks, but it means lectures first carded before 2026-11-03 get figures only by back-fill.
  - **The canon's wording:** the model did see PHYS 207's AC generator and PHYS 221's rainbow, and skipped both as
    "already carded". Canon 24 now says that a figure's facts already being text cards is no reason to skip it. Only an
    existing figure card is.
  - MEEN 221 L29 (kinematics examples) and MATH 309 L10 had nothing that qualifies.
- **Round 2 (2026-11-04),** proposed for review:
  - NUEN 201 L04's line spectra and L10's Rutherford apparatus, now that their labels are found;
  - from today's decks, PHYS 207 L12's AC generator (slip rings, brushes; "Armature" has pen over it) and
    step-up transformer, and PHYS 221 L08's EM spectrum (six bands; "Visible light" left showing).
  - The written Michelson–Morley and hydrogen-series notes were revised through `/drafts/<id>/revise`: "Light
    Detector" and "Balmer series" were added as the last card numbers, so the existing cards keep their history.
  - Also fixed: noise beside a label (a stray "~", tick marks read as "Tt") no longer blocks it. Only a word of
    three or more letters or digits can make a label longer.
- **Back-fill, round 3 (2026-11-04):** PHYS 207 L02–L11, PHYS 221 L01–L07, and MATH 309 L01–L10. That's 26 decks
  and 405 candidate slides. NUEN 201 was already covered (L02–L14). Proposed for review:

  | Figure | Hidden |
  |---|---|
  | PHYS 207 L08 slide 7, resistor color bands (Aman wrote "flashcard?" beside it) | First digit, Second digit, Multiplier, Tolerance |
  | PHYS 221 L02 slide 15, H₂'s molar heat capacity vs temperature | Translation, Rotation, Vibration |
  | PHYS 221 L03 slide 18, four processes from one state on a pV-diagram | Isobaric, Isothermal, Isochoric, Adiabatic |
  | PHYS 221 L04 slide 19, refrigerator cycle (both pictures) | Compressor, Condenser, Expansion valve, Evaporator |

  Considered and left out:
  - **MATH 309:** its pictures are unlabeled sketches of subspaces and projections.
  - **PHYS 207 L02–L05, L07, L09–L11:** worked examples and field-line sketches. The DC motor on L10 is already
    carded from PHYS 217's cutaway.
  - **The four electrostatic quantities (PHYS 207 L06):** the formulas stay visible, so it's a text card.
  - **The heating curve (PHYS 221 L01):** "boiling" reads as "boiliny", and "onward:" blocks "Gaseous phase", so
    what's left is guessable.
  - **The phase diagram (PHYS 221 L02):** the slide's own callouts point at both the triple and critical points.
  - **The radio block diagrams (PHYS 221 L07):** the mixer, detector, and amplifier boxes are too small to read.
