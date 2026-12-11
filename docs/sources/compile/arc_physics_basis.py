"""One book from the ARC physics basis (J. Plasma Phys. 92, 2026): a chapter per paper, no inner bookmarks."""

import pathlib
import sys

from pypdf import PdfReader, PdfWriter

sys.stdout.reconfigure(encoding="utf-8")
D = pathlib.Path(sys.argv[1])
P = [
    (3375166, "Editorial: the high-field tokamak physics basis for ARC (Creely, E65)"),
    (3375171, "Overview of the physics basis for the ARC fusion power plant (Hillesheim et al., E69)"),
    (3375172, "Performance and transport in the ARC tokamak (Howard et al., E67)"),
    (3375174, "ARC physics basis: magnetohydrodynamics (Leuthold et al., E49)"),
    (3375169, "Power and particle exhaust for the ARC fusion power plant (Eich, Body et al., E66)"),
    (3375167, "ARC disruption physics and strategy (Sweeney et al., E68)"),
]
w = PdfWriter()
n = 0
for i, (k, t) in enumerate(P, 1):
    r = PdfReader(D / f"arc_{k}.pdf")
    for pg in r.pages:
        w.add_page(pg)
    w.add_outline_item(f"Chapter {i}: {t}", n)
    print(i, n + 1, t)
    n += len(r.pages)
w.add_metadata(
    {"/Title": "The Physics Basis for the ARC Fusion Power Plant", "/Author": "Alexander J. Creely and others"}
)
w.write(D / "arc_book.pdf")
print(n)
