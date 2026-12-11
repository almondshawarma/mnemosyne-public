"""scripts/check_tex.py: what a guide's build must pass before it ships (document canon §7–8)."""
import importlib.util
import shutil
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_tex", ROOT / "scripts" / "check_tex.py")
assert spec and spec.loader
ct: Any = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ct)


def test_inputs_are_inlined_and_commented_ones_left_out(tmp_path: Path) -> None:
    (tmp_path / "parts").mkdir()
    (tmp_path / "parts" / "one.tex").write_text("One \\input{parts/two}\n", encoding="utf-8")
    (tmp_path / "parts" / "two.tex").write_text("Two.\n", encoding="utf-8")
    (tmp_path / "preamble.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    main = tmp_path / "guide.tex"
    main.write_text("\\input{preamble}\n\\begin{document}\n\\input{parts/one.tex} % trailing\n"
                    "% \\input{missing}\n50\\% off\n\\end{document}\n", encoding="utf-8")
    flat = ct.flatten(main)
    assert "\\input" not in flat.replace("% \\input{missing}", "")
    assert "\\documentclass{article}" in flat and "One % ---- parts/two (flattened) ----\nTwo.\n" in flat
    assert "% trailing" in flat and "50\\% off" in flat
    assert [p.name for p in ct.sources(main)] == ["guide.tex", "preamble.tex", "one.tex", "two.tex"]
    (tmp_path / "loop.tex").write_text("\\input{loop}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inputs itself"):
        ct.flatten(tmp_path / "loop.tex")


def test_hardcoded_section_numbers_fail(tmp_path: Path) -> None:
    f = tmp_path / "g.tex"
    f.write_text("as in Section~3, and Sections~4--5\nSection~\\ref{sec:x} is fine\n% Section~2 in a comment\n",
                 encoding="utf-8")
    found = ct.hardcoded([f], tmp_path)
    assert [x.split(":")[1] for x in found] == ["1", "1"] and "Section~3" in found[0]


LOG = """This is pdfTeX, Version 3.141592653-2.6-1.40.26 (MiKTeX 24.1) (preloaded format=pdflatex 2026.11.1)
./guide.tex:120: Undefined control sequence.
l.120 \\foo
          {bar}
Overfull \\hbox (3.21pt too wide) in paragraph at lines 88--91
Underfull \\hbox (badness 10000) in paragraph at lines 5--6
LaTeX Warning: Reference `sec:uncert' on page 12 undefined on input line 338.
LaTeX Warning: Label `eq:1' multiply defined.
LaTeX Warning: There were undefined references.
"""


def test_the_log_is_read_for_everything_that_fails() -> None:
    r = ct.Report(tex="g.tex", pdf="g.pdf")
    ct.read_log(LOG, r)
    assert r.errors and r.errors[0].startswith("./guide.tex:120: Undefined control sequence.")
    assert r.overfull == ["3.21pt in paragraph at lines 88--91"] and r.underfull == 1
    assert r.undefined == ["sec:uncert (page 12, input line 338)"] and r.multiply_defined == ["eq:1"]
    assert r.unsettled and not r.ok


def test_wrapped_log_lines_are_joined() -> None:
    long = "LaTeX Warning: Reference `sec:a-very-long-label-name-that-wraps-around' on page 3 undefined on input line 9."
    wrapped = "\n".join(long[i:i + ct.LOG_WIDTH] for i in range(0, len(long), ct.LOG_WIDTH))
    r = ct.Report(tex="g.tex")
    ct.read_log(wrapped, r)
    assert r.undefined == ["sec:a-very-long-label-name-that-wraps-around (page 3, input line 9)"]


def test_contact_sheets_show_every_page(tmp_path: Path) -> None:
    import pymupdf  # pyright: ignore[reportMissingTypeStubs]

    doc: Any = pymupdf.open()  # pyright: ignore[reportUnknownMemberType]
    for n in range(14):
        doc.new_page().insert_text((72, 72), f"page {n + 1}")
    doc.save(tmp_path / "g.pdf")
    doc.close()
    sheets = ct.contact_sheets(tmp_path / "g.pdf", tmp_path / "sheets")
    assert [p.name for p in sheets] == ["sheet-01.png", "sheet-02.png"], "twelve to a sheet"
    assert all(p.stat().st_size > 1000 for p in sheets)
    assert [p.name for p in ct.render_pages(tmp_path / "g.pdf", [2, 99], tmp_path / "pages")] == ["page-002.png"]


@pytest.mark.skipif(shutil.which("latexmk") is None, reason="needs latexmk (MiKTeX on the laptop)")
def test_a_build_with_a_dangling_ref_and_a_typed_section_number_fails(tmp_path: Path) -> None:
    (tmp_path / "body.tex").write_text("\\section{A}\\label{sec:a}See \\ref{sec:a} and \\ref{sec:nowhere}.\n"
                                       "As Section~1 says.\n", encoding="utf-8")
    main = tmp_path / "guide.tex"
    main.write_text("\\documentclass{article}\n\\begin{document}\n\\input{body}\n\\end{document}\n",
                    encoding="utf-8")
    r = ct.check(main, [1])
    assert r.pdf and Path(r.pdf).exists() and r.pages == 1
    assert Path(r.flat or "").name == "guide-flat.tex" and "\\input" not in Path(r.flat or "").read_text()
    assert r.undefined and r.undefined[0].startswith("sec:nowhere") and len(r.hardcoded) == 1 and not r.ok
    assert r.sheets and r.renders
    (tmp_path / "body.tex").write_text("\\section{A}\\label{sec:a}See Section~\\ref{sec:a}.\n", encoding="utf-8")
    assert ct.check(main, [], sheets=False).ok
