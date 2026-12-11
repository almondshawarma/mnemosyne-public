"""Render parts of the Code of Federal Regulations from eCFR into PDFs for Calibre, on the laptop.

    uv run scripts/cfr_pdf.py OUT_DIR 10:20 10:50 ...          # title:part, as of eCFR's latest date
    uv run scripts/cfr_pdf.py OUT_DIR 10:20 --date 2026-12-02  # as of a given date

Each part becomes OUT_DIR/cfr-<title>-<part>.pdf, with a bookmark for every subpart, section, and appendix
("§ 20.1201 Occupational dose limits for adults."), so the book tools can read it by section ("20.1201"). The page
footer is the page number, so printed pages are PDF pages. OUT_DIR/cfr.json records each part's name, the eCFR date
it's current to, and its latest amendment date: that pair is the version books.yaml keeps and the watch compares.

Why eCFR and not govinfo's annual print edition: the annual edition is revised only as of each January 1, and the NRC
amended Part 50 six times in 2026. eCFR is updated daily. It isn't the official legal edition; the cover line says so.
Chromium (Microsoft Edge, on this laptop) prints the HTML: its --generate-pdf-document-outline turns headings into
bookmarks. eCFR asks for compressed responses and a descriptive User-Agent; one request per part.
"""

import argparse
import gzip
import html
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ECFR = "https://www.ecfr.gov"
UA = "mnemosyne-source-watch/1.0 (self-hosted study tool)"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

CSS = """
@page { size: Letter; margin: 0.7in 0.75in 0.8in 0.75in;
  @bottom-center { content: counter(page); font: 9pt Georgia, serif; } }
body { font: 10.5pt/1.38 'Source Serif 4', Georgia, serif; color: #111; }
h1 { font-size: 17pt; margin: 0 0 6pt; } h2 { font-size: 13pt; margin: 16pt 0 4pt; break-after: avoid; }
h3, h4 { font-size: 10.5pt; margin: 10pt 0 3pt; break-after: avoid; }
p { margin: 3pt 0; } table { border-collapse: collapse; font-size: 8pt; margin: 6pt 0; }
td, th { border: 0.5pt solid #888; padding: 1pt 3pt; vertical-align: top; }
a { color: inherit; text-decoration: none; } img { max-width: 100%; }
.cover { font: 9pt Consolas, monospace; border-bottom: 0.5pt solid #888; padding-bottom: 6pt; margin-bottom: 12pt; }
.inline-head { font-weight: bold; }
.citation, .editorial-note, .footnotes, .source { font-size: 8.5pt; color: #333; }
.indent-1 { margin-left: 1.5em; } .indent-2 { margin-left: 3em; } .indent-3 { margin-left: 4.5em; }
.indent-4 { margin-left: 6em; }
"""


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=120) as r:
        body = r.read()
        return gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body


def latest_date(title: int) -> str:
    titles = json.loads(get(f"{ECFR}/api/versioner/v1/titles.json"))["titles"]
    return next(t["up_to_date_as_of"] for t in titles if t["number"] == title)


def amended(title: int, part: str, date: str) -> str | None:
    """The part's latest amendment date on or before `date`."""
    versions = json.loads(get(f"{ECFR}/api/versioner/v1/versions/title-{title}.json?part={part}"))["content_versions"]
    dates = [v["amendment_date"] for v in versions if v["amendment_date"] <= date]
    return max(dates) if dates else None


def tidy(body: str) -> str:
    """Headings that aren't sections (Authority, Source, Footnotes, Cross Reference, Editorial Note) become bold
    text, so the outline holds only subparts, sections, and appendices; a heading's line break becomes a space."""
    body = re.sub(r"<h([1-6])([^>]*class=\"inline-header\"[^>]*)>(.*?)</h\1>", r'<span class="inline-head">\3</span>',
                  body, flags=re.DOTALL)
    body = re.sub(r"<h6([^>]*)>(.*?)</h6>", r'<p class="inline-head"\1>\2</p>', body, flags=re.DOTALL)
    body = re.sub(r"<h4([^>]*)>\s*((?:Footnotes|Cross Reference|Editorial Note|Source)[^<]*)</h4>",
                  r'<p class="inline-head"\1>\2</p>', body, flags=re.DOTALL)
    return re.sub(r"(<h[1-4][^>]*>)(.*?)(</h[1-4]>)", lambda m: m[1] + re.sub(r"\s*\n\s*", " ", m[2]).strip() + m[3],
                  body, flags=re.DOTALL)


def retitle(pdf: Path, page: str) -> None:
    """Chromium's outline joins a wrapped heading's lines without a space ('AGAINSTRADIATION'): put back each
    bookmark's title from the HTML heading it was made from, in order, when the counts agree."""
    import pymupdf  # pyright: ignore[reportMissingTypeStubs]

    heads = [html.unescape(re.sub(r"<[^>]+>", "", m[1])).strip()
             for m in re.finditer(r"<h[1-6][^>]*>(.*?)</h[1-6]>", page, re.DOTALL)]
    doc = pymupdf.open(pdf)
    toc = doc.get_toc()
    if len(toc) != len(heads):
        print(f"  {pdf.name}: {len(toc)} bookmarks for {len(heads)} headings; titles left as Chromium made them")
        doc.close()
        return
    doc.set_toc([[lvl, head, p] for (lvl, _, p), head in zip(toc, heads)])
    doc.saveIncr()
    doc.close()


def part_name(body: str) -> str:
    m = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.DOTALL)
    raw = html.unescape(re.sub(r"<[^>]+>", "", m[1] if m else "")).strip()
    name = re.sub(r"^PART \d+\w*\s*[—–-]\s*", "", raw)
    small = {"and", "of", "for", "to", "the", "in", "on", "a", "an", "or", "by", "under", "at"}
    words = name.lower().split()
    return " ".join(w if i and w in small else "-".join(x[:1].upper() + x[1:] for x in w.split("-"))
                    for i, w in enumerate(words))


def render(title: int, part: str, date: str, out: Path) -> dict[str, str | None]:
    body = get(f"{ECFR}/api/renderer/v1/content/enhanced/{date}/title-{title}?part={part}").decode("utf-8")
    name = part_name(body)
    cite = f"{title} CFR Part {part}"
    page = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{cite}: {html.escape(name)}</title>'
            f"<style>{CSS}</style></head><body><div class=\"cover\">{cite} &middot; eCFR, up to date as of {date} "
            f"&middot; {ECFR}/on/{date}/title-{title}/part-{part} &middot; rendered for reading; the official text is "
            f"the eCFR and the Federal Register.</div>{tidy(body)}</body></html>")
    pdf = (out / f"cfr-{title}-{part}.pdf").resolve()
    pdf.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src = Path(tmp) / "part.html"
        src.write_text(page, encoding="utf-8")
        # Edge hands the job to a child and can return before the PDF is written: wait for the file to settle.
        subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        "--generate-pdf-document-outline", f"--user-data-dir={Path(tmp) / 'profile'}",
                        f"--print-to-pdf={pdf}", src.as_uri()], check=True, capture_output=True, timeout=600)
        size = -1
        for _ in range(300):
            if pdf.is_file() and pdf.stat().st_size == size and size > 0:
                break
            size = pdf.stat().st_size if pdf.is_file() else -1
            time.sleep(2)
    if not pdf.is_file():
        sys.exit(f"Edge printed nothing for {cite}")
    retitle(pdf, page)
    return {"title": str(title), "part": part, "name": name, "asof": date, "amended": amended(title, part, date),
            "file": pdf.name}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("parts", nargs="+", help="title:part, e.g. 10:20")
    ap.add_argument("--date")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    index = a.out / "cfr.json"
    done: dict[str, object] = json.loads(index.read_text()) if index.exists() else {}
    for tp in a.parts:
        t, p = tp.split(":")
        date = a.date or latest_date(int(t))
        info = render(int(t), p, date, a.out)
        done[tp] = info
        print(f"{t} CFR {p}: {info['name']} (as of {date}, last amended {info['amended']})")
        index.write_text(json.dumps(done, indent=1))


if __name__ == "__main__":
    main()
