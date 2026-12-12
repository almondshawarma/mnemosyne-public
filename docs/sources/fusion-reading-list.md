# Fusion and IAEA reading list

**Studying this as a course?** The curriculum built on this list is FUSN 101, *Fusion Energy Fundamentals*
(Obsidian: `Main Notes/School/Other/Fusion Energy Fundamentals/`; every document below carries the Paperless tag
`FUSN-101`). This file stays the catalogue: everything pulled, where it is, and what wasn't.

Pulled 2026-12-04 for Aman: how fusion machines are designed, and how their systems work, from the organizations
that build them (ITER, CFS/MIT, General Atomics' DIII-D, PPPL, ORNL, Helion, W7-X, JT-60SA, Type One, NIF) and the
safety frameworks they answer to (IAEA, DOE, NRC). These are only free official copies: nothing bought, and nothing from mirrors.

**Where things are**

- **Calibre** holds the long references. They're shelved under *Fusion*, and the safety standards are also under
  *Regulation and licensure*. Read them with the book tools by section:
  - `mnemosyne_book_read iter-ebh-1 "7.3"`;
  - `mnemosyne_book_read sparc-physics-basis "ch 2"`;
  - `mnemosyne_book_search "shattered pellet"`.
- **Paperless** holds the short documents (type Reference) and the papers (type Paper). They're filed without
  the `mnemosyne` tag. Add the tag to a paper when you start it, and the 04:15 job cards it
  (`papers.py`: its prerequisites are checked against your cards and books first).
- **Watches** (`config/watch.yaml`) flag new versions:
  - `iter-ebh`: a new Engineering Basis Handbook chapter (every 14 days);
  - `iter-reports`: ITER's technical-reports page;
  - `doe-fusion-roadmap`: the roadmap PDF's hash;
  - reminders for the IAEA World Fusion Outlook (`iaea-wfo`, yearly), IAEA safety standards (`iaea-fusion-safety`),
    and the plans no page announces (`fusion-programme-plans`: JT-60SA, DOE-STD-6002/6003, Helion);
  - `nrc-fusion-rule` (already there): the NRC's fusion machine rule.

A handful of these (marked *math in images*) have a garbled equation layer. The book tools then send page images
for the math, so quote the equations from those images, never from the text.

## The tracks, in order

Work down a track. The tracks themselves can run side by side. Each line is *what it is → why it's on the list*.

### A. Foundations: the physics every machine rests on

1. **IAEA *Fusion Physics*** (Kikuchi, Lackner, Tran, 2012), Calibre 101 `iaea-fusion-physics`, *math in images*.
   The IAEA's own graduate text, and the backbone of the list: confinement, transport (2.3), MHD, heating, the
   diagnostics chapter, ICF. Read a chapter before the machine papers that lean on it.
2. **Hutchinson, *Introduction to Plasma Physics I*** (MIT 22.611J notes, 2003), Calibre 119 `hutchinson-22611`:
   MIT's graduate plasma course in five chapters (shielding, drifts, collisions, fluids and MHD, waves). Free on
   OCW, joined into one book. Next to Chen (Calibre 28), which you already know, it's the deeper second pass.

### B. One whole machine, start to finish: ITER

1. **Summary of the ITER Final Design Report** (EDA DS 22, 2001), Calibre 103 `iter-fdr-summary`: the whole
   machine in one sitting, as designed in 2001.
2. **ITER Engineering Basis Handbook, Vol. 1, ch. 3–4** (2025–26), Calibre 111 `iter-ebh-1`: ITER's own account of
   what the machine is for and what makes it unlike anything before it.
3. **ITER Research Plan** (ITR-24-005, 2024), Calibre 104 `iter-research-plan`, *math in images*: what the
   machine will do, campaign by campaign, under the 2024 baseline.
4. **Loarte et al. (2025)**, *The new ITER baseline, research plan and open R&D issues*, Paperless 759:
   why the baseline changed (tungsten wall, staging) and what is still unknown.
5. **ITR-25-005** (2025), Paperless 747: the questions ITER hands to today's tokamaks, which is why
   DIII-D, W7-X and JT-60SA run the experiments they do.

### C. Design engineering: how a machine this size gets designed and built

1. **EBH Vol. 1, ch. 6–8 and 10**, Calibre 111: the project's genesis and design evolution, validation through
   R&D (7.3), managing the design (8.x), and the lessons learned (10).
2. **EBH Vol. 2, 6.1 and the other released sections**, Calibre 112 `iter-ebh-2`: anatomy of the plant, system by
   system. More sections arrive every month or so; the `iter-ebh` watch says when.
3. **ITR-26-009, Codes and standards for ITER's structural design**, Calibre 105 `iter-codes`: which code governs
   which component (RCC-MR, ASME, EN), and why.
4. **ITER Technical Basis** (EDA DS 24, 2002), Calibre 102 `iter-tech-basis`: the 816-page reference behind the
   2001 design. Dip into it from the other entries, since it isn't meant to be read straight through.
5. **ITER Vacuum Handbook** (ITR-19-004), Calibre 106 `iter-vacuum`, *math in images*: what a vacuum system must
   meet to connect to ITER. Pairs with your lab-vacuum work.

### D. CFS: the compact high-field path

1. **Sorbom et al. (2015)**, *ARC*, Paperless 753: the MIT design that became Commonwealth Fusion
   Systems: why REBCO magnets shrink a tokamak.
2. **SPARC Physics Basis, ch. 2, 3 and 7** (J. Plasma Phys. 2020), Calibre 113 `sparc-physics-basis`: the
   overview (Creely), the predicted core performance (Rodriguez-Fernandez), and MHD stability and disruptions
   (Sweeney), the one that matters most for control. Each chapter is one paper; the others cover the pedestal,
   divertor, ICRF and fast ions.
3. **Hartwig et al. (2024)**, *The SPARC Toroidal Field Model Coil Program*, Paperless 754: how a
   20 T HTS magnet was designed, built and tested.
4. **ARC Physics Basis** (J. Plasma Phys. 2026), Calibre 137 `arc-physics-basis`: SPARC's sequel, the power plant.
   Read ch. 2 (Hillesheim, the overview) and ch. 6 (Sweeney, disruptions); one chapter per paper.

### E. Control and diagnostics: from raw signal to plasma state (your goal)

1. **Ferron et al. (1998)**, *Real time equilibrium reconstruction* (rtEFIT, DIII-D), Paperless 755:
   magnetic signals become the plasma's shape and current in real time. This is state estimation, the thing you
   want to do.
2. **Margo et al. (2019)**, *Current State of DIII-D Plasma Control System*, Paperless 756: the system
   around it: acquisition, real-time computers, GPU feedback, ML.
3. **ITER Plant Control Design Handbook and CODAC overview**: the other session's iter-codac work (Calibre 100);
   how every ITER plant system plugs into central control. EPICS underneath, like your own IOCs.
4. ***Fusion Physics*, the diagnostics chapter**, Calibre 101: what each diagnostic measures and why.
5. **Helion: how Polaris is measured**, Paperless 752: four of Helion's own posts (plasma,
   neutron and electrical diagnostics, its D-T run), one bookmark each. These are blog posts, and haven't been peer reviewed.
6. **ITER Electrical Design Handbook: EMC, earthing, cabling** (Calibre 108 `iter-emc`, 109 `iter-earthing`,
   110 `iter-cabling`, with 107 `iter-edh-codes` for the standards): how to keep a diagnostic's signal clean next
   to megawatts of power supplies. Directly useful to your hardware.
7. **Baylor et al. (2019)**, *Shattered pellet injection*, Paperless 763: ORNL's injector, the
   actuator ITER chose for disruption mitigation.
8. **Mazon et al. (2025)**, *Diagnostics*, Calibre 138 `itpa-diagnostics`: 195 pages on every ITER instrument, by
   the people building them. Dip in by chapter: 1 (what each instrument is for), 6 (lasers, polarimetry), 10 (control)
   and 11 (Bayesian integrated data analysis, your field).
9. **Boivin et al. (2005)**, *DIII-D diagnostic systems*, Paperless 830: the whole set on the machine you'd work on.
10. **SPARC's instruments** (2024): neutrons (Raj, Paperless 827), X-rays (Vezinet, 828), and the crystal
    spectrometers that measure ion temperature (Perks, 829). Reinke's overview of all ~50 is free, but its site
    (pubs.aip.org) blocks scripts.
11. **Lewis et al. (2021)**, *Bayesian inference of fuel magnetization in MagLIF*, Paperless 832: what estimation looks
    like when the shot lasts nanoseconds.

### F. The other machines: design choices compared

1. **Holcomb et al. (2024)**, *DIII-D research for ITER and fusion energy*, Paperless 757.
2. **Grulke et al. (2026)**, *Overview of Wendelstein 7-X high-performance operation*, Paperless 760:
   the stellarator alternative, at its 2024–25 records.
3. **Menard et al. (2012)**, *NSTX Upgrade*, Paperless 762: PPPL's spherical tokamak.
4. **JT-60SA Research Plan v4.0** (2018), Calibre 114 `jt60sa-research-plan`, *math in images*: the
   superconducting tokamak built to de-risk ITER (Japan and Europe).
5. **Rapp et al. (2020)**, *MPEX*, Paperless 758: ORNL's linear device for plasma-facing materials.
6. **Anderson et al. (2025)**, then **Hegna et al. (2025)**, *Infinity Two*, Paperless 767 and
   768: Type One Energy's stellarator pilot plant. Read the introduction first, then the physics.
7. **Kirtley & Milroy (2023)**, then **Lackner et al. (2026)**, Paperless 764 and
   765: Helion's FRC compression scaling, then IPP's critique of it. Read them as a pair, and judge
   the argument yourself.
8. **Abu-Shawareb et al. (2024)**, NIF's target gain above unity, Paperless 766: the inertial route, for
   contrast.
9. **Lion et al. (2025)**, *Stellaris*, Paperless 772: Proxima Fusion's compact high-field stellarator plant, the
   design-study counterpart to W7-X's experiments.
10. **Zhang et al. (2019)**, *Sustained neutron production from a sheared-flow stabilized Z-pinch*, Paperless 773:
    the FuZE result behind Zap Energy.
11. **Pacific Fusion (2025)**, *AMPS*, Paperless 826, after **Yager-Elorriaga et al. (2022)**, *Magneto-inertial
    fusion on Z*, Paperless 831: the pulsed-power route, and the Sandia experiments it scales up from.
12. **Munaretto (2026)**, NSTX-U colloquium slides, Paperless 833: PPPL's machine and its measurements in 40 slides.

### G. Safety and regulation: what a fusion plant has to answer to

1. **INSAG-10, *Defence in Depth in Nuclear Safety*** (1996), Paperless 748: the idea everything below
   builds on.
2. **SF-1, *Fundamental Safety Principles*** (2006), Paperless 749: the top of the IAEA standards
   hierarchy. Then **INSAG-12** (1999), Paperless 770: the basic safety principles behind the design requirements.
   Look up any term of art in the **IAEA Safety and Security Glossary** (2022), Paperless 771.
3. **SSR-2/1 Rev. 1, *Safety of Nuclear Power Plants: Design*** (2016), Calibre 116 `iaea-ssr-2-1`: the fission
   design requirements that fusion safety cases borrow from.
4. **IAEA-TECDOC-2076** (2024), Calibre 117 `iaea-tecdoc-2076`, *math in images*: how those principles carry over
   to fusion power plants. The IAEA's fusion Safety Report is still in preparation; the `iaea-fusion-safety`
   reminder looks for it.
5. **DOE-STD-6002-96** (requirements) and **DOE-STD-6003-96** (guidance), Paperless 750 and
   751: DOE's magnetic-fusion safety standards, still current. 6003 is a scan, so its text is OCR.
6. **The NRC fusion machine rule** (Paperless 730, watched as `nrc-fusion-rule`): the US regulates fusion under
   the byproduct-material framework (10 CFR Part 30), not as a reactor.
7. **GSR Part 3, the Basic Safety Standards** (2014), Calibre 115 `iaea-gsr-3`: radiation protection. Use it as a
   reference: it's where dose limits and exposure situations come from.

### H. Strategy: where the field is going

1. **IAEA World Fusion Outlook 2026**, Paperless 745: every device and programme worldwide, yearly.
2. **DOE Fusion S&T Roadmap** (June 2026), Paperless 746, and the **FESAC long-range plan**
   *Powering the Future* (2020), Calibre 118 `fesac-lrp`: the US plan, then the community report it builds on.
3. **JASON, *Prospects for Low Cost Fusion Development*** (2018), Paperless 769: an outside review of
   the cheaper concepts (magneto-inertial and others) for ARPA-E.
4. **Federici et al. (2019)**, *Europe's DEMO staged design*, Paperless 761: the preprint, since
   the journal version is paywalled. What comes after ITER in Europe.

## Which IAEA documents to learn from

In order of use to you:

1. **_Fusion Physics_** (track A), the IAEA's textbook.
2. **World Fusion Outlook** (H), yearly.
3. **INSAG-10, then SF-1, then TECDOC-2076** (G). This is the safety path from fission into fusion: SF-1's ten
   principles are what every safety case cites, and TECDOC-2076 applies them to fusion.
4. **SSR-2/1 and GSR Part 3** as references, not as reading.
5. The **ITER EDA Documentation Series** (FDR summary, Technical Basis), which the IAEA published for ITER.

Skip the rest of the IAEA's fission-only Safety Guides for now. The fusion Safety Report and INSAG-12 are the next
IAEA items worth pulling (see below).

## Not pulled

**Paywalled** (try the TAMU library):

- Steinhauer (2020) and Roche et al. (2021) on C-2W, TAE's FRC diagnostics (AIP, behind a bot check);
- Federici et al., Nucl. Fusion 59 (2019), the published version (the preprint is filed);
- the textbooks: Hutchinson, *Principles of Plasma Diagnostics*; Wesson, *Tokamaks*; Freidberg, *Plasma Physics
  and Fusion Energy*.

**Free, pulled later the same day:** Hutchinson's 22.611J notes (Calibre 119), INSAG-12 (Paperless 770), the
IAEA Safety and Security Glossary (771), Stellaris (772), and Zhang et al. 2019 (773). MIT OCW has no 22.67J or
22.63 course pages; its 22.012 *Seminar: Fusion and Plasma Physics* (2006) slides are linked from the course
instead of being pulled.

Some sites block scripts and were left alone: iaea.org's publication pages, pubs.aip.org and pure.mpg.de. The
JASON report came through the browser instead. Reinke et al. (2024), *Overview of the early campaign diagnostics for
SPARC* (Rev. Sci. Instrum. 95, 103518, open access) waits on that: it needs the browser and a Save click.
