"""scripts/guide_nav.py: a guide grown from PDF parts keeps its links, outline and contents, and a guide that
lost them can't be published (the Sig-Detect guide shipped three times without them, 2026-11-21)."""
import importlib.util
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod: Any = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gn = _load("guide_nav")
needs_latex = pytest.mark.skipif(shutil.which("pdflatex") is None, reason="needs pdflatex (MiKTeX on the laptop)")

PREAMBLE = (r"\documentclass[11pt]{article}\usepackage[letterpaper,margin=1in]{geometry}"
            r"\usepackage{hyperref}")


def _pdf(folder: Path, name: str, body: str) -> Path:
    tex = folder / f"{name}.tex"
    tex.write_text(PREAMBLE + r"\begin{document}" + body + r"\end{document}", encoding="utf-8")
    for _ in range(2):  # twice: the contents and \ref settle on the second pass
        subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", tex.name], cwd=folder,
                       check=True, capture_output=True)
    return folder / f"{name}.pdf"


@pytest.fixture
def guide(tmp_path: Path) -> Path:
    """Part one: a title page with a contents, §1 and §2 (with a cross-reference). Part two: §3, appended."""
    _pdf(tmp_path, "original",
         r"\title{Tiny guide}\author{}\date{}\maketitle\tableofcontents\newpage"
         r"\section{First topic}\label{s:one}Text.\newpage"
         r"\section{Second topic}As in Section~\ref{s:one}.\newpage")
    _pdf(tmp_path, "part3", r"\setcounter{page}{4}\setcounter{section}{2}"
                            r"\section{Added later}This builds on Section 1.")
    import pymupdf  # pyright: ignore[reportMissingTypeStubs]
    doc = pymupdf.open(tmp_path / "original.pdf")
    head = doc[0].search_for("Contents")[0]
    manifest = {
        "slug": "tiny", "sections": [{"n": 1, "name": "First", "page": 2}, {"n": 2, "name": "Second", "page": 3},
                                     {"n": 3, "name": "Added", "page": 4}],
        "assemble": {"parts": ["original.pdf", "part3.pdf"],
                     "contents": [{"page": 1, "rect": [72, round(head.y1) + 8, 540, 720]}]},
    }
    (tmp_path / "guide.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return tmp_path


@needs_latex
def test_a_plain_page_merge_is_refused(guide: Path) -> None:
    """What happened on 2026-11-21: merging pages drops the outline and the named links."""
    import pymupdf  # pyright: ignore[reportMissingTypeStubs]
    merged = pymupdf.open()
    for part in ("original.pdf", "part3.pdf"):
        merged.insert_pdf(pymupdf.open(guide / part))
    merged.save(guide / "naive.pdf")
    manifest = yaml.safe_load((guide / "guide.yaml").read_text(encoding="utf-8"))
    problems = gn.check_navigation(guide / "naive.pdf", manifest)
    assert any("no outline" in p for p in problems)


@needs_latex
def test_stale_contents_is_refused(guide: Path) -> None:
    """Links and outline intact, but the printed contents doesn't list the added section."""
    import pymupdf  # pyright: ignore[reportMissingTypeStubs]
    out = gn.assemble(guide)
    doc = pymupdf.open(out)
    toc = doc.get_toc()
    doc.close()
    stale = pymupdf.open()
    for part in ("original.pdf", "part3.pdf"):
        stale.insert_pdf(pymupdf.open(guide / part))
    stale.set_toc(toc)  # outline fixed, contents page still the old one
    stale.save(guide / "stale.pdf")
    manifest = yaml.safe_load((guide / "guide.yaml").read_text(encoding="utf-8"))
    problems = gn.check_navigation(guide / "stale.pdf", manifest)
    listed = [p for p in problems if "isn't listed" in p]
    assert len(listed) == 1 and "§3" in listed[0]   # §1-2 are printed; only the added §3 is missing
    # (the plain merge also lost the contents' links, so §1-2 rightly get "no contents link" problems too)


@needs_latex
def test_assemble_restores_links_outline_and_contents(guide: Path) -> None:
    import pymupdf  # pyright: ignore[reportMissingTypeStubs]
    out = gn.assemble(guide)
    manifest = yaml.safe_load((guide / "guide.yaml").read_text(encoding="utf-8"))
    assert gn.check_navigation(out, manifest) == []
    doc = pymupdf.open(out)
    assert [(lvl, t, p) for lvl, t, p in doc.get_toc()] == [
        (1, "1 First topic", 2), (1, "2 Second topic", 3), (1, "3 Added later", 4)]
    goto = [(pno + 1, lk["page"] + 1) for pno in range(doc.page_count) for lk in doc[pno].get_links()
            if lk["kind"] == pymupdf.LINK_GOTO]
    assert {(1, 2), (1, 3), (1, 4)} <= set(goto)  # every contents line, including the added section
    assert (3, 2) in goto                          # §2's \ref to §1, a named link in the original, survives
    assert (4, 2) in goto                          # "Section 1" in the added part now links to §1
    assert "Added later" in doc[0].get_text()      # the printed contents lists it


def test_select_sections_keeps_only_the_named_sections() -> None:
    guide_py = _load("guide")
    payload = {"source": {}, "cards": [{"tags": ["src::guide::g::s7"]}, {"tags": ["src::guide::g::s8"]},
                                       {"tags": ["src::guide::g::s8", "topic::x"]}]}
    assert guide_py.select_sections(payload, "g", None) == payload
    assert len(guide_py.select_sections(payload, "g", [8])["cards"]) == 2
    with pytest.raises(SystemExit):
        guide_py.select_sections(payload, "g", [9])
