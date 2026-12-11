import sys

from pypdf import PdfReader, PdfWriter

C = [
    ("Introduction to diagnostic measurement in ITER", 6),
    ("Plasma-metallic wall interaction: divertor power flux, impurity and tritium retention", 29),
    ("Status of the diagnostics of fusion products at ITER", 39),
    ("Progress in ITER diagnostics: active spectroscopy", 63),
    ("Passive emission diagnostics for high performance metal tokamaks", 78),
    ("Laser aided diagnostics", 93),
    ("Microwave diagnostics", 110),
    ("Influence of radiation effects on the refinement of the ITER design", 124),
    ("Diagnostic mirrors for ITER: status and perspectives", 134),
    ("Synthetic diagnostics for real time plasma control studies and diagnostic design", 150),
    ("Integrated data analysis and validation", 161),
]
r = PdfReader(sys.argv[1])
w = PdfWriter(clone_from=r)
for i, (t, p) in enumerate(C, 1):
    w.add_outline_item(f"Chapter {i}: {t}", p)
w.add_outline_item("References", 178)
w.write(sys.argv[2])
