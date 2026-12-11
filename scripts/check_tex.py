"""Check a guide's LaTeX before it ships (mnemosyne-guide skill, document canon §7–8), from the laptop.

    uv run scripts/check_tex.py docs/guides/qm-linalg/guide.tex
    uv run scripts/check_tex.py docs/guides/qm-linalg/guide.tex --page 5 --page 12

1. **Flatten.** Every `\\input` and `\\include` is inlined (recursively; commented-out ones stay out) into
   `<name>-flat.tex` beside the source: the one file that ships.
2. **Lint the source.** A hardcoded section number (`Section~3`, `Sections~2`) fails: use `\\label`/`\\ref` (the
   first guide's build had three wrong ones).
3. **Compile the flat file** with `latexmk -pdf` (so it's proven to compile standalone) into `<dir>/build/`, and copy
   the PDF next to the source as `<name>.pdf`.
4. **Read the log.** Errors, overfull boxes, undefined references or citations, multiply defined labels, and labels
   that never settled fail. Underfull boxes are counted, not failed.
5. **Contact sheets.** Every page as a thumbnail, twelve to a PNG, in `<dir>/build/sheets/`; `--page N` also renders
   page N full size. Look at them: an almost-empty page, a box split badly, a link turned the wrong color.

Exit status 1 when anything failed; the summary is printed as JSON last (`--json` prints only that).
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pymupdf  # pyright: ignore[reportMissingTypeStubs]

INPUT = re.compile(r"\\(input|include)\s*\{([^}]+)\}")
HARDCODED = re.compile(r"\bSections?~\d")
LOG_WIDTH = 79      # TeX wraps log lines at max_print_line (79): a line exactly this long continues on the next

ERROR = re.compile(r"^(?:! .*|[^:\s]+\.tex:\d+: .*)$")
OVERFULL = re.compile(r"^Overfull \\[hv]box \(([\d.]+)pt too (?:wide|high)\)(.*)$")
UNDERFULL = re.compile(r"^Underfull \\[hv]box")
UNDEFINED = re.compile(r"(?:LaTeX|pdfTeX|Package \w+) Warning: (?:Reference|Citation|Hyper reference) `([^']*)' on page "
                       r"(\d+) undefined(?: on input line (\d+))?")
MULTIPLY = re.compile(r"LaTeX Warning: Label `([^']*)' multiply defined")
UNSETTLED = re.compile(r"LaTeX Warning: (?:Label\(s\) may have changed|There were undefined references)")


@dataclass
class Report:
    tex: str
    flat: str | None = None
    pdf: str | None = None
    pages: int = 0
    errors: list[str] = field(default_factory=list[str])
    overfull: list[str] = field(default_factory=list[str])
    undefined: list[str] = field(default_factory=list[str])
    multiply_defined: list[str] = field(default_factory=list[str])
    unsettled: bool = False
    hardcoded: list[str] = field(default_factory=list[str])
    underfull: int = 0
    sheets: list[str] = field(default_factory=list[str])
    renders: list[str] = field(default_factory=list[str])

    @property
    def ok(self) -> bool:
        return not (self.errors or self.overfull or self.undefined or self.multiply_defined or self.unsettled
                    or self.hardcoded) and self.pdf is not None


# ---------- source ----------

def uncommented(line: str) -> str:
    """A line up to its first unescaped %."""
    m = re.search(r"(?<!\\)%", line)
    return line[:m.start()] if m else line


def resolve(base: Path, name: str) -> Path:
    path = base / name.strip()
    return path if path.suffix == ".tex" or path.exists() else path.with_name(path.name + ".tex")


def flatten(tex: Path, seen: tuple[Path, ...] = ()) -> str:
    """The source with every \\input/\\include inlined, relative to the main file's folder, as LaTeX resolves them.
    An \\include starts a new page, as it would have."""
    tex = tex.resolve()
    if tex in seen:
        raise ValueError(f"{tex.name} inputs itself")
    root = seen[0].parent if seen else tex.parent
    out: list[str] = []
    for line in tex.read_text(encoding="utf-8").splitlines(keepends=True):
        code = uncommented(line)
        pieces: list[str] = []
        at = 0
        for m in INPUT.finditer(code):
            child = resolve(root, m.group(2))
            if not child.exists():
                raise FileNotFoundError(f"{tex.name}: \\{m.group(1)}{{{m.group(2)}}} not found")
            body = flatten(child, (*seen, tex) if seen else (tex,))
            pieces += [code[at:m.start()], "\\clearpage\n" if m.group(1) == "include" else "",
                       f"% ---- {m.group(2)} (flattened) ----\n", body.rstrip("\n") + "\n",
                       "\\clearpage\n" if m.group(1) == "include" else ""]
            at = m.end()
        out.append("".join(pieces) + line[at:] if pieces else line)
    return "".join(out)


def sources(tex: Path, seen: tuple[Path, ...] = ()) -> list[Path]:
    """The main file and everything it inputs."""
    tex = tex.resolve()
    if tex in seen:
        return []
    root = seen[0].parent if seen else tex.parent
    found = [tex]
    for line in tex.read_text(encoding="utf-8").splitlines():
        for m in INPUT.finditer(uncommented(line)):
            child = resolve(root, m.group(2))
            if child.exists():
                found += sources(child, (*seen, tex) if seen else (tex,))
    return found


def hardcoded(files: list[Path], base: Path) -> list[str]:
    """Section numbers typed in instead of \\ref'd: `Section~3` goes stale the moment a section moves."""
    out: list[str] = []
    for f in files:
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            for m in HARDCODED.finditer(uncommented(line)):
                rel = f.relative_to(base) if f.is_relative_to(base) else f
                out.append(f"{rel}:{n}: {m.group(0)}… (use \\ref to a \\label)")
    return out


# ---------- the log ----------

def unwrap(log: str) -> list[str]:
    """The log's lines with TeX's 79-column wrapping undone."""
    lines: list[str] = []
    carry = ""
    for raw in log.splitlines():
        carry += raw
        if len(raw) != LOG_WIDTH:
            lines.append(carry)
            carry = ""
    if carry:
        lines.append(carry)
    return lines


def read_log(log: str, report: Report) -> None:
    lines = unwrap(log)
    for i, line in enumerate(lines):
        if ERROR.match(line):
            context = " | ".join(x.strip() for x in lines[i + 1:i + 3] if x.strip())
            report.errors.append(f"{line.strip()}{f'  [{context}]' if context else ''}"[:400])
        elif m := OVERFULL.match(line):
            report.overfull.append(f"{m.group(1)}pt{m.group(2)}".strip())
        elif UNDERFULL.match(line):
            report.underfull += 1
        for m in UNDEFINED.finditer(line):
            where = f"page {m.group(2)}" + (f", input line {m.group(3)}" if m.group(3) else "")
            item = f"{m.group(1)} ({where})"
            if item not in report.undefined:
                report.undefined.append(item)
        for m in MULTIPLY.finditer(line):
            if m.group(1) not in report.multiply_defined:
                report.multiply_defined.append(m.group(1))
        if UNSETTLED.search(line):
            report.unsettled = True


# ---------- compile ----------

def compile_tex(flat: Path, build: Path, report: Report) -> Path | None:
    """latexmk -pdf until the references settle. The PDF, or None when none was written."""
    latexmk = shutil.which("latexmk")
    if latexmk is None:
        report.errors.append("latexmk isn't on PATH (MiKTeX on the laptop has it)")
        return None
    build.mkdir(parents=True, exist_ok=True)
    cmd = [latexmk, "-pdf", "-interaction=nonstopmode", "-file-line-error", f"-outdir={build}", flat.name]
    run = subprocess.run(cmd, cwd=flat.parent, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=900, check=False)
    log = build / flat.with_suffix(".log").name
    if log.exists():
        read_log(log.read_text(encoding="utf-8", errors="replace"), report)
    elif run.returncode:
        report.errors.append(f"latexmk failed before writing a log: {(run.stderr or run.stdout)[-400:]}")
    pdf = build / flat.with_suffix(".pdf").name
    if run.returncode and not report.errors:
        report.errors.append(f"latexmk exited {run.returncode}: {(run.stdout or run.stderr)[-400:]}")
    return pdf if pdf.exists() else None


# ---------- looking at it ----------

def contact_sheets(pdf: Path, out: Path, cols: int = 4, rows: int = 3, width: float = 200.0,
                   dpi: int = 110) -> list[Path]:
    """Every page as a thumbnail with its number, cols×rows to a sheet, as PNGs."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("sheet-*.png"):
        old.unlink()
    src: Any = pymupdf.open(pdf)  # pyright: ignore[reportUnknownMemberType]
    sheets: list[Path] = []
    try:
        n = int(src.page_count)
        if n == 0:
            return []
        first = src[0].rect
        height = width * float(first.height) / float(first.width)
        gap, label = 8.0, 14.0
        per = cols * rows
        for s in range(0, n, per):
            count = min(per, n - s)
            used_rows = -(-count // cols)
            sheet: Any = pymupdf.open()  # pyright: ignore[reportUnknownMemberType]
            try:
                page = sheet.new_page(width=cols * (width + gap) + gap, height=used_rows * (height + gap + label) + gap)
                for k in range(count):
                    r, c = divmod(k, cols)
                    x0, y0 = gap + c * (width + gap), gap + r * (height + gap + label)
                    box = pymupdf.Rect(x0, y0 + label, x0 + width, y0 + label + height)
                    page.draw_rect(box, color=(0.75, 0.75, 0.75), width=0.5)
                    page.show_pdf_page(box, src, s + k)
                    page.insert_text((x0, y0 + label - 3), f"p. {s + k + 1}", fontsize=9)
                path = out / f"sheet-{s // per + 1:02d}.png"
                page.get_pixmap(dpi=dpi).save(path)
                sheets.append(path)
            finally:
                sheet.close()
    finally:
        src.close()
    return sheets


def render_pages(pdf: Path, numbers: list[int], out: Path, dpi: int = 110) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    doc: Any = pymupdf.open(pdf)  # pyright: ignore[reportUnknownMemberType]
    paths: list[Path] = []
    try:
        for n in numbers:
            if 1 <= n <= int(doc.page_count):
                path = out / f"page-{n:03d}.png"
                doc[n - 1].get_pixmap(dpi=dpi).save(path)
                paths.append(path)
    finally:
        doc.close()
    return paths


def page_count(pdf: Path) -> int:
    doc: Any = pymupdf.open(pdf)  # pyright: ignore[reportUnknownMemberType]
    try:
        return int(doc.page_count)
    finally:
        doc.close()


# ---------- main ----------

def check(tex: Path, pages: list[int], flatten_it: bool = True, sheets: bool = True) -> Report:
    tex = tex.resolve()
    report = Report(tex=str(tex))
    files = sources(tex)
    report.hardcoded = hardcoded(files, tex.parent)
    target = tex
    if flatten_it and len(files) > 1:
        target = tex.with_name(f"{tex.stem}-flat.tex")
        target.write_text(flatten(tex), encoding="utf-8", newline="\n")
        report.flat = str(target)
    elif flatten_it:
        report.flat = str(tex)        # nothing to inline: the source is already the one file
    build = tex.parent / "build"
    pdf = compile_tex(target, build, report)
    if pdf is None:
        return report
    shipped = tex.with_suffix(".pdf")
    shutil.copy2(pdf, shipped)
    report.pdf = str(shipped)
    report.pages = page_count(shipped)
    if sheets:
        report.sheets = [str(p) for p in contact_sheets(shipped, build / "sheets")]
    if pages:
        report.renders = [str(p) for p in render_pages(shipped, pages, build / "pages")]
    return report


def show(report: Report) -> None:
    def section(title: str, items: list[str]) -> None:
        if items:
            print(f"{title} ({len(items)}):")
            for x in items[:40]:
                print(f"  {x}")
            if len(items) > 40:
                print(f"  … and {len(items) - 40} more")
    section("errors", report.errors)
    section("overfull boxes", report.overfull)
    section("undefined references", report.undefined)
    section("multiply defined labels", report.multiply_defined)
    section("hardcoded section numbers", report.hardcoded)
    if report.unsettled:
        print("references never settled (rerun latexmk, or a label is missing)")
    print(f"{'OK' if report.ok else 'FAILED'}: {report.pages} pages, {report.underfull} underfull boxes"
          + (f"; PDF {report.pdf}" if report.pdf else "") + (f"; {len(report.sheets)} contact sheets in "
                                                             f"{Path(report.sheets[0]).parent}" if report.sheets else ""))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tex", type=Path)
    ap.add_argument("--page", type=int, action="append", default=[], help="also render this page full size")
    ap.add_argument("--no-flatten", action="store_true", help="compile the source as it is")
    ap.add_argument("--no-sheets", action="store_true")
    ap.add_argument("--json", action="store_true", help="print only the JSON summary")
    args = ap.parse_args(argv)
    if not args.tex.exists():
        ap.error(f"{args.tex} not found")
    report = check(args.tex, args.page, not args.no_flatten, not args.no_sheets)
    if not args.json:
        show(report)
    print(json.dumps(asdict(report) | {"ok": report.ok}, ensure_ascii=False))
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
