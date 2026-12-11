"""A guide PDF's navigation: assemble one from parts, and check it before it ships (mnemosyne-guide §7-8).

    uv run scripts/guide_nav.py assemble docs/guides/<slug>     # parts -> guide.pdf, links/outline/contents
    uv run scripts/guide_nav.py check docs/guides/<slug> [--pdf <file>]

**Why this exists.** A guide whose early LaTeX source is lost (one built in a chat and never committed) can
only grow by appending new parts as PDFs. Merging PDFs page by page silently drops every LaTeX link (they
point at *named* destinations the merge doesn't carry), the bookmark outline, and leaves the printed contents
listing only the old sections. The Sig-Detect guide shipped like that for three republishes (2026-11-21).

**assemble** reads the manifest's ``assemble:`` block::

    assemble:
      parts: [original.pdf, part7.pdf, part8.pdf]     # in page order; later parts built with check_tex.py
      unnumbered: [Dictionary, Check yourself, Further reading]   # level-1 outline titles without a number
      contents:                                        # where the printed contents live (1-based page, PDF points)
        - {page: 2, rect: [72, 648, 540, 737]}
        - {page: 3, rect: [72, 70, 540, 737]}
      display: {"D2": "$D^2$"}                         # optional: outline text -> LaTeX for the contents

It appends the parts (pages never move, so card page links hold), re-creates every link with named
destinations resolved to page numbers, rebuilds the outline (sections numbered in page order), re-typesets
the contents in the given area (Latin Modern, every line a link), links each "Section N.M" mention after the
first part, then runs **check** and refuses to write a PDF that fails it.

**check** is what ``scripts/guide.py publish --pdf`` runs before uploading. A PDF fails when:

1. an internal link points at a page that doesn't exist, or at a named destination that doesn't resolve;
2. the outline is empty, or a manifest section has no level-1 outline entry starting on its ``page``;
3. a level-1 outline title doesn't appear in the front matter (the pages before the first section): the
   printed contents is missing it;
4. a level-1 outline entry has no front-matter link to its page: the contents line isn't clickable.

Rules 3-4 apply only when the guide prints a contents (a line reading "Contents" on the pages up to and
including the one the first section starts on); short guides without one aren't failed for it. Sections are
found in the outline at any level (exam sets nest theirs under "Review Guide").
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

import pymupdf  # pyright: ignore[reportMissingTypeStubs]
import yaml

SEC_H, SUB_H = 15.0, 13.0  # contents line heights (pt): sections, subsections


def _norm(s: str) -> str:
    """Compare text the way a reader would: LaTeX prints ' as ’ and fi as one glyph; outlines keep the plain form."""
    s = unicodedata.normalize("NFKC", s)
    s = s.translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"',
                                   "–": "-", "—": "-", " ": " "}))
    return re.sub(r"\s+", " ", s).strip().lower()


# --------------------------------------------------------------------------- check

def check_navigation(pdf: Path, manifest: dict[str, Any]) -> list[str]:
    """Problems with a guide PDF's links, outline and contents; empty means it can ship."""
    with pymupdf.open(pdf) as doc:  # closed after: Windows can't replace a file that's still open
        return _check(doc, manifest)


def _check(doc: Any, manifest: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    names = doc.resolve_names()
    for pno in range(doc.page_count):
        for link in doc[pno].get_links():
            if link["kind"] == pymupdf.LINK_GOTO and not 0 <= link["page"] < doc.page_count:
                problems.append(f"p. {pno + 1}: link to page {link['page'] + 1}, which doesn't exist")
            elif link["kind"] == pymupdf.LINK_NAMED:
                name = link.get("nameddest") or link.get("name")
                if name not in names:
                    problems.append(f"p. {pno + 1}: link to named destination {name!r}, which doesn't resolve")

    toc = doc.get_toc()
    sections = manifest.get("sections") or []
    if not toc:
        problems.append("the PDF has no outline (bookmarks): a page merge drops it; use guide_nav.py assemble")
        return problems
    # Each manifest section's heading: the shallowest outline entry starting on its page (exam sets nest a level).
    heading: dict[int, str] = {}
    for s in sections:
        here = [(lvl, title) for lvl, title, page in toc if page == int(s["page"])]
        if not here:
            problems.append(f"§{s['n']} ({s['name']}): no outline entry starts on its page {s['page']}")
        else:
            heading[int(s["n"])] = min(here)[1]

    # A printed contents, if the guide has one, must list and link every section. (Short guides may have none.)
    first = min((int(s["page"]) for s in sections), default=1)
    front = range(first)  # through the first section's page: a contents can run onto the page §1 starts on
    text = _norm(" ".join(doc[p].get_text() for p in front))
    has_contents = any(_norm(line) == "contents" for p in front for line in doc[p].get_text().splitlines())
    if has_contents:
        targets = {lk["page"] + 1 for p in front for lk in doc[p].get_links() if lk["kind"] == pymupdf.LINK_GOTO}
        targets |= {names[lk.get("nameddest") or lk.get("name")]["page"] + 1 for p in front
                    for lk in doc[p].get_links() if lk["kind"] == pymupdf.LINK_NAMED
                    and (lk.get("nameddest") or lk.get("name")) in names}
        for s in sections:
            title = heading.get(int(s["n"]))
            if title is None:
                continue
            # The heading's first few plain words, in order, allowing a couple of tokens between them:
            # math in a title ("$\lambda=\ell(\ell+1)$") comes out differently in the outline and on the page.
            words = re.findall(r"\w+", _norm(re.sub(r"^\d+(\.\d+)*\.?\s+", "", title)))[:4]
            probe = r"\b" + r"\W+(?:\w+\W+){0,2}?".join(map(re.escape, words)) + r"\b"
            if words and not re.search(probe, text):
                problems.append(f"contents: §{s['n']} {title!r} isn't listed in the printed contents")
            if int(s["page"]) not in targets:
                problems.append(f"contents: no contents link goes to §{s['n']} {title!r} (p. {s['page']})")
    return problems


# ------------------------------------------------------------------------ assemble

def _entries(folder: Path, cfg: dict[str, Any]) -> list[tuple[int, str, str, int]]:
    """(level, number, title, absolute page) for every outline entry, numbered in page order."""
    unnumbered = set(cfg.get("unnumbered") or [])
    out: list[tuple[int, str, str, int]] = []
    offset, n1, n2 = 0, 0, 0
    for part in cfg["parts"]:
        doc = pymupdf.open(folder / part)
        for level, title, page in doc.get_toc():
            title = re.sub(r"^\d+(\.\d+)*\s+", "", title)  # a part's own outline may carry numbers already
            if level == 1:
                if title in unnumbered:
                    num = ""
                else:
                    n1, n2 = n1 + 1, 0
                    num = str(n1)
            else:
                n2 += 1
                num = f"{n1}.{n2}"
            out.append((min(level, 2), num, title, page + offset))
        offset += doc.page_count
    return out


def _merge(folder: Path, parts: list[str]) -> Any:
    out = pymupdf.open()
    offset = 0
    for part in parts:
        src = pymupdf.open(folder / part)
        names = src.resolve_names()
        out.insert_pdf(src, links=False, annots=False)
        for pno in range(src.page_count):
            page = out[pno + offset]
            for link in src[pno].get_links():
                if link["kind"] == pymupdf.LINK_URI:
                    page.insert_link({"kind": pymupdf.LINK_URI, "from": link["from"], "uri": link["uri"]})
                    continue
                target = None
                if link["kind"] == pymupdf.LINK_NAMED:
                    d = names.get(link.get("nameddest") or link.get("name"))
                    if d is not None:
                        target = (d["page"], d.get("to"))
                elif link["kind"] == pymupdf.LINK_GOTO:
                    target = (link["page"], link.get("to"))
                if target is not None:
                    to = pymupdf.Point(target[1]) if target[1] else pymupdf.Point(72, 72)
                    page.insert_link({"kind": pymupdf.LINK_GOTO, "from": link["from"],
                                      "page": target[0] + offset, "to": to})
        offset += src.page_count
    return out


def _tex(title: str, display: dict[str, str]) -> str:
    for a, b in display.items():
        title = title.replace(a, b)
    return title.replace("&", r"\&").replace("%", r"\%").replace("#", r"\#")


def _typeset(items: list[tuple[int, str, str, int]], areas: list[tuple[int, Any]], display: dict[str, str],
             workdir: Path) -> list[tuple[Any, list[tuple[int, float, float]]]]:
    chunks: list[list[tuple[int, str, str, int]]] = [[]]
    used = 0.0
    for it in items:
        h = SEC_H if it[0] == 1 else SUB_H
        if used + h > areas[len(chunks) - 1][1].height and chunks[-1]:
            if len(chunks) == len(areas):
                raise SystemExit("assemble: the contents don't fit the given areas; add an area or shorten titles")
            chunks.append([])
            used = 0.0
        chunks[-1].append(it)
        used += h
    results: list[tuple[Any, list[tuple[int, float, float]]]] = []
    for (pno, rect), chunk in zip(areas, chunks):
        lines, spans, y = [], [], 0.0
        for level, num, title, page in chunk:
            h = SEC_H if level == 1 else SUB_H
            if level == 1:
                body = rf"\textbf{{\makebox[22pt][l]{{{num}}}{_tex(title, display)}}}\hfill\textbf{{{page}}}"
            else:
                body = rf"\hspace*{{22pt}}\makebox[28pt][l]{{{num}}}{_tex(title, display)}\dotfill{page}"
            # A fixed invisible strut gives every line the same baseline; \kern0pt keeps its depth inside the box.
            lines.append(rf"\vbox to {h}pt{{\vfil\hbox to \linewidth{{\vrule height 8.5pt depth 3pt width 0pt "
                         rf"{body}}}\kern0pt}}")
            spans.append((page, y, y + h))
            y += h
        tex = (r"\documentclass[11pt]{article}\usepackage[T1]{fontenc}\usepackage{lmodern}\usepackage{amsmath}"
               rf"\usepackage[paperwidth={rect.width}pt,paperheight={rect.height}pt,margin=0pt]{{geometry}}"
               r"\pagestyle{empty}\setlength{\parindent}{0pt}\begin{document}\offinterlineskip"
               + "\n".join(lines) + r"\vfill\end{document}")
        tmp = Path(tempfile.mkdtemp(dir=workdir))
        (tmp / "toc.tex").write_text(tex, encoding="utf-8")
        subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "toc.tex"], cwd=tmp,
                       check=True, capture_output=True)
        pdf = pymupdf.open(tmp / "toc.pdf")
        if pdf.page_count != 1:  # lines taller than budgeted spill onto a page nobody stamps
            raise SystemExit(f"assemble: contents for p. {pno + 1} spilled onto {pdf.page_count} pages")
        results.append((pdf, spans))
    return results


def assemble(folder: Path) -> Path:
    """Build ``<folder>/guide.pdf`` from the manifest's ``assemble:`` parts; refuses to write a failing PDF."""
    manifest = yaml.safe_load((folder / "guide.yaml").read_text(encoding="utf-8"))
    cfg = manifest.get("assemble")
    if not cfg:
        sys.exit(f"{folder / 'guide.yaml'} has no assemble: block (see this script's docstring)")
    items = _entries(folder, cfg)
    doc = _merge(folder, list(cfg["parts"]))
    doc.set_toc([[lvl, f"{num} {title}".strip(), page] for lvl, num, title, page in items])

    areas = [(int(a["page"]) - 1, pymupdf.Rect(*a["rect"])) for a in cfg.get("contents") or []]
    workdir = folder / "build"
    workdir.mkdir(exist_ok=True)
    if areas:
        for (pno, rect), (pdf, spans) in zip(areas, _typeset(items, areas, cfg.get("display") or {}, workdir)):
            page = doc[pno]
            for link in page.get_links():  # the old contents' links go with the old contents
                if rect.intersects(link["from"]):
                    page.delete_link(link)
            page.add_redact_annot(rect + (-6, 0, 6, 0), fill=(1, 1, 1))
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)  # pyright: ignore[reportAttributeAccessIssue]
            page.show_pdf_page(rect, pdf, 0)
            for target, y0, y1 in spans:
                page.insert_link({"kind": pymupdf.LINK_GOTO, "page": target - 1, "to": pymupdf.Point(72, 72),
                                  "from": pymupdf.Rect(rect.x0, rect.y0 + y0, rect.x1, rect.y0 + y1)})

    # "Section N.M" in parts after the first -> that section's page.
    pages = {num: page for _, num, _, page in items if num}
    first_added = pymupdf.open(folder / cfg["parts"][0]).page_count
    for pno in range(first_added, doc.page_count):
        page = doc[pno]
        taken = [lk["from"] for lk in page.get_links()]
        for num in sorted(set(re.findall(r"Sections? (\d+(?:\.\d+)?)", page.get_text())), key=len, reverse=True):
            if num not in pages:
                continue
            for r in page.search_for(f"Section {num}"):
                if not any(r.intersects(t) for t in taken):
                    page.insert_link({"kind": pymupdf.LINK_GOTO, "from": r, "page": pages[num] - 1,
                                      "to": pymupdf.Point(72, 72)})
                    taken.append(r)

    out = folder / "guide.pdf"
    tmp_out = workdir / "guide-assembled.pdf"
    doc.save(tmp_out, garbage=3, deflate=True)
    doc.close()
    problems = check_navigation(tmp_out, manifest)
    if problems:
        sys.exit("assemble: the assembled PDF fails its navigation check:\n  " + "\n  ".join(problems))
    tmp_out.replace(out)
    return out


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # pyright: ignore[reportAttributeAccessIssue]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["assemble", "check"])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--pdf", type=Path, help="check this PDF instead of <folder>/guide.pdf")
    a = ap.parse_args()
    if a.action == "assemble":
        out = assemble(a.folder)
        doc = pymupdf.open(out)
        links = sum(len(doc[p].get_links()) for p in range(doc.page_count))
        print(f"OK {out}: {doc.page_count} pages, {len(doc.get_toc())} outline entries, {links} links")
        return
    manifest = yaml.safe_load((a.folder / "guide.yaml").read_text(encoding="utf-8"))
    problems = check_navigation(a.pdf or a.folder / "guide.pdf", manifest)
    if problems:
        print("FAILED:\n  " + "\n  ".join(problems))
        sys.exit(1)
    print("OK: links resolve, the outline covers every section, and the contents list and link each one")


if __name__ == "__main__":
    main()
