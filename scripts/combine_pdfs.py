# /// script
# requires-python = ">=3.12"
# dependencies = ["pymupdf"]
# ///
"""Join an exam set's PDFs into the one document filed in Paperless (the mnemosyne-exam skill, step 5f), keeping
each part's bookmarks under a top-level entry and every link working, and say which page each heading starts on,
for the manifest's section pages and the cards' `Source` pages.

    uv run scripts/combine_pdfs.py out.pdf "Review Guide=guide.pdf" "Solutions=sol.pdf" --find "1 Charges in" ...

Links (Aman, 2026-11-16: the links are always made): a part's own links survive, the contents page's included
(Chrome prints them as named destinations, which a plain page copy drops, so they're rebuilt as page links). Every
"§4" or "§4.2" in any part becomes a link to that section of the first part (the review guide), unless a link is
already there; a number the guide has no section for ("Young §27.2") is left alone.

It prints the combined bookmarks with their pages (1-based, as Paperless and `#page=` count): the sections' pages.
`--find` adds the first page whose text contains each string (a box's title, for a card's page).
"""
import argparse
import io
import re
import sys

import pymupdf

SECTION_REF = re.compile(r"§(\d+(?:\.\d+)*)")
NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\s")


def covered(page: pymupdf.Page, rect: pymupdf.Rect) -> bool:
    return any(pymupdf.Rect(link["from"]).intersects(rect) for link in page.get_links())


def section_links(out: pymupdf.Document, sections: dict[str, int]) -> int:
    """Link each § mention to its section's page. Returns how many links were added."""
    added = 0
    for page in out:
        for x0, y0, x1, y1, word, *_ in page.get_text("words"):
            m = SECTION_REF.search(word)
            if m is None or m[1] not in sections:
                continue
            rect = pymupdf.Rect(x0, y0, x1, y1)
            if covered(page, rect):
                continue
            page.insert_link({"kind": pymupdf.LINK_GOTO, "from": rect, "page": sections[m[1]] - 1,
                              "to": pymupdf.Point(0, 0)})
            added += 1
    return added


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("parts", nargs="+", help="Title=path.pdf, in order; § links point into the first")
    ap.add_argument("--find", nargs="*", default=[])
    a = ap.parse_args()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")   # headings like "Ampère" on a Windows console
    out = pymupdf.open()
    toc: list[list[object]] = []
    sections: dict[str, int] = {}
    for n, part in enumerate(a.parts):
        title, path = part.split("=", 1)
        src = pymupdf.open(path)
        start = out.page_count
        out.insert_pdf(src)
        rebuilt = 0
        for i in range(src.page_count):
            for link in src[i].get_links():
                if link["kind"] == pymupdf.LINK_NAMED and link.get("page", -1) >= 0:
                    out[start + i].insert_link({"kind": pymupdf.LINK_GOTO, "from": link["from"],
                                                "page": start + int(link["page"]),
                                                "to": link.get("to") or pymupdf.Point(0, 0)})
                    rebuilt += 1
        entries = src.get_toc(simple=False)
        toc.append([1, title, start + 1])
        toc += [[lvl + 1, t, p + start] for lvl, t, p, *_ in entries]
        if n == 0:
            for _, t, p, *_ in entries:
                if (m := NUMBERED.match(str(t))) and m[1] not in sections:
                    sections[m[1]] = int(p) + start
        print(f"{title}: {src.page_count} pages, {rebuilt} contents links rebuilt")
    out.set_toc(toc)
    print(f"§ links added: {section_links(out, sections)}")
    out.save(a.out, garbage=3, deflate=True)
    print(a.out, out.page_count, "pages")
    for needle in a.find:
        page = next((i + 1 for i in range(out.page_count) if needle in out[i].get_text()), None)
        print(f"{page}\t{needle}")
    for level, title, page, *_ in out.get_toc(simple=False):
        if level <= 3:
            print(f"{page}\t{'  ' * (level - 1)}{title}")


if __name__ == "__main__":
    main()
