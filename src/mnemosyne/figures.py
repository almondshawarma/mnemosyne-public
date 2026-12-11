"""Figures on cards (docs/figures-plan.md): an M-Occlusion card hides labelled parts of a figure on a lecture slide.

The model says *what*: which page, which labels to hide, the header. The geometry comes from the PDF, because vision
models place boxes loosely: the figure is an embedded image or a cluster of vector drawings, and each label is a line
of the page's text layer, or a word Tesseract reads in one of its pictures. A label still missing gets a second look
(`RETRIES`: each picture read on its own), and one never found is left for Aman, never guessed.
Coordinates in the Occlusion field are fractions of the cropped image, as Anki's image occlusion stores them.
"""

import hashlib
import re
import shutil
import sqlite3
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import pymupdf  # pyright: ignore[reportMissingTypeStubs]

from mnemosyne.cards import OCCLUSION, CardIn
from mnemosyne.ledger.db import now


@dataclass(frozen=True)
class Box:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def area(self) -> float:
        return max(0.0, self.x1 - self.x0) * max(0.0, self.y1 - self.y0)

    def union(self, other: "Box") -> "Box":
        return Box(min(self.x0, other.x0), min(self.y0, other.y0), max(self.x1, other.x1), max(self.y1, other.y1))

    def pad(self, by: float) -> "Box":
        return Box(self.x0 - by, self.y0 - by, self.x1 + by, self.y1 + by)

    def clamp(self, to: "Box") -> "Box":
        return Box(max(self.x0, to.x0), max(self.y0, to.y0), min(self.x1, to.x1), min(self.y1, to.y1))

    def overlaps(self, other: "Box") -> bool:
        return self.x0 < other.x1 and other.x0 < self.x1 and self.y0 < other.y1 and other.y0 < self.y1


@dataclass(frozen=True)
class Label:
    text: str
    box: Box


@dataclass(frozen=True)
class Figure:
    """A resolved figure: the image to store and the Occlusion field that hides its labels."""
    filename: str
    data: bytes
    occlusion: str
    crop: Box
    found: list[str] = field(default_factory=list[str])
    missing: list[str] = field(default_factory=list[str])


Labeler = Callable[[Any, Box], list[Label]]   # (page, region) → labels in it; the text layer, or OCR later


def norm(text: str) -> str:
    """'Stator  Magnets' and 'stator magnets' match; so do 'Commutators' and 'Commutator'."""
    t = re.sub(r"[^a-z0-9 ]+", " ", text.casefold())
    return re.sub(r"\s+", " ", t).strip()


def same_label(a: str, b: str) -> bool:
    x, y = norm(a), norm(b)
    return bool(x) and (x == y or x.rstrip("s") == y.rstrip("s"))


def text_labels(page: Any, region: Box) -> list[Label]:
    """Each text line inside the region, as one label (a line keeps 'Stator Magnets' together)."""
    return text_labels_from(page, region)


def word(lab: Label) -> bool:
    """Three or more letters or digits: a word that could continue a label, not OCR noise."""
    return len(norm(lab.text).replace(" ", "")) >= 3


def stacked(a: Label, b: Label) -> bool:
    """b is the next line of a label printed over several lines: just below a, overlapping it across. A word with no
    tall letters ('series', 'screen') has a box that starts lower than its line does, so its top is measured as if it
    were as tall as a: the gap under 'Balmer' looked 10.1 pt against a 10.0 pt limit (NUEN 201 L11 slide 17)."""
    height = a.box.y1 - a.box.y0
    gap = min(b.box.y0, b.box.y1 - height) - a.box.y1
    return -0.3 * height <= gap < 0.9 * height and a.box.x0 < b.box.x1 and b.box.x0 < a.box.x1


def beside(a: Label, b: Label) -> bool:
    """b is the next word of a on the same line (OCR in sparse mode gives words, not lines)."""
    ha, hb = a.box.y1 - a.box.y0, b.box.y1 - b.box.y0
    shared = min(a.box.y1, b.box.y1) - max(a.box.y0, b.box.y0)
    # A line's height, not a stacked label's: the slide's bullets 40 pt left of 'Coherent / Light / Source' aren't
    # the label's next word (NUEN 201 L03 slide 8)
    return shared >= 0.5 * min(ha, hb) and 0 <= b.box.x0 - a.box.x1 < 1.2 * min(ha, hb)


def phrases(labels: Sequence[Label], most: int = 3) -> list[Label]:
    """Every line, and every run of up to `most` lines or words read as one: stacked ('Coherent' / 'Light' /
    'Source') or side by side ('Field' 'winding')."""
    out = list(labels)
    runs = [[lab] for lab in labels]
    for _ in range(most - 1):
        runs = [[*run, b] for run in runs for b in labels
                if b not in run and (stacked(run[-1], b) or beside(run[-1], b))]
        for run in runs:
            box = run[0].box
            for lab in run[1:]:
                box = box.union(lab.box)
            out.append(Label(" ".join(lab.text for lab in run), box))
    return out


def find_labels(labels: Sequence[Label], wanted: Sequence[str]) -> dict[str, list[Label]]:
    """Every place each wanted label is printed. A figure can name two parts alike (Michelson–Morley's two
    mirrors): both are hidden on that label's card. A single line wins over a run of lines that also matches."""
    found: dict[str, list[Label]] = {}
    candidates = phrases(labels)

    def whole(hit: Label) -> bool:
        """Not part of a longer label: 'Mirror' isn't the end of 'Semi-silvered mirror'. Only a word makes a label
        longer: a '~' or tick marks read as 'Tt' beside it don't (PHYS 207 L12's transformer, PHYS 221's spectrum)."""
        return not any(word(o) and (beside(o, hit) or beside(hit, o))
                       and not (hit.box.x0 <= o.box.x0 and o.box.x1 <= hit.box.x1) for o in labels)

    for want in wanted:
        hits: list[Label] = []
        for lab in candidates:
            if same_label(lab.text, want) and whole(lab) and not any(lab.box.overlaps(h.box) for h in hits):
                hits.append(lab)
        if hits:
            found[want] = hits
    return found


def tsv_labels(tsv: str, origin: Box, zoom: float, min_conf: float = 50) -> list[Label]:
    """Tesseract's TSV words, back in PDF points: each confident word is a label; `phrases` joins them."""
    out: list[Label] = []
    for row in tsv.splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5" or not re.search(r"[A-Za-z0-9]", cols[11]):
            continue   # a leader line read as '—' isn't a word, and mustn't make a label look longer than it is
        try:
            left, top, width, height, conf = (float(c) for c in cols[6:11])
        except ValueError:
            continue
        if conf >= min_conf:
            out.append(Label(cols[11].strip(), Box(origin.x0 + left / zoom, origin.y0 + top / zoom,
                                                   origin.x0 + (left + width) / zoom, origin.y0 + (top + height) / zoom)))
    return out


def pictures(page: Any) -> list[Box]:
    """The page's embedded images, without a full-page background."""
    big = Box(*page.rect).area * 0.9
    return [b for info in page.get_image_info() if 0 < (b := Box(*info["bbox"])).area < big]


def tesseract(page: Any, clip: Box, dpi: int, psm: int) -> list[Label]:
    """Tesseract's confident words in one clip of the page, in PDF points; empty if it isn't installed or fails."""
    if shutil.which("tesseract") is None:
        return []
    zoom = dpi / 72
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=pymupdf.Rect(clip.x0, clip.y0, clip.x1, clip.y1),
                          alpha=False)
    try:
        done = subprocess.run(["tesseract", "stdin", "stdout", "--psm", str(psm), "-l", "eng", "tsv"],
                              input=pix.tobytes("png"), capture_output=True, timeout=90, check=True)
    except (subprocess.SubprocessError, OSError):
        return []
    return tsv_labels(done.stdout.decode("utf-8", "replace"), clip, zoom)


def picture_pass(psm: int, dpi: int = 300) -> Labeler:
    """A second look, run only when a label is missing: each picture read on its own. The whole-slide pass misses
    words a picture alone reads ("Light Detector" in its box, "Gold foil" in 5-pt type); block mode (psm 6) reads
    "Absorption" on L04's spectra, which sparse mode never does."""
    def read(page: Any, region: Box) -> list[Label]:
        return [w for p in pictures(page) if p.overlaps(region) for w in tesseract(page, p.clamp(region), dpi, psm)]
    return read


RETRIES: tuple[Labeler, ...] = (picture_pass(11), picture_pass(6))


def merged(labels: Sequence[Label], more: Sequence[Label]) -> list[Label]:
    """`labels` plus the words of another pass that aren't already there (same word, overlapping box)."""
    return [*labels, *(m for m in more if not any(norm(m.text) == norm(lab.text) and m.box.overlaps(lab.box)
                                                  for lab in labels))]


def ocr_labels(page: Any, region: Box, dpi: int = 200) -> list[Label]:
    """Labels drawn into the page's pictures (a photo's callouts, a scanned diagram), read with Tesseract in its
    sparse-text mode, which finds scattered callouts that page layout analysis misses. Only the pictures are read:
    the slide's own words are in its text layer already. Empty when Tesseract isn't installed (the api image has it;
    a laptop may not)."""
    inside = [p for p in pictures(page) if p.overlaps(region)]
    if not inside:
        return []
    # The whole region at once: Tesseract reads a cutaway's small callouts from the full slide that it misses in a
    # tight crop of the picture (PHYS 217 L11 slide 11). Words outside the pictures are dropped after.
    words = tesseract(page, region, dpi, 11)
    return [w for w in words if any(p.pad(3).x0 <= w.box.x0 and w.box.x1 <= p.pad(3).x1 and
                                    p.pad(3).y0 <= w.box.y0 and w.box.y1 <= p.pad(3).y1 for p in inside)]


def text_labels_from(page: Any, region: Box) -> list[Label]:
    out: list[Label] = []
    for block in page.get_text("dict", clip=pymupdf.Rect(region.x0, region.y0, region.x1, region.y1))["blocks"]:
        for line in block.get("lines", []):
            words = "".join(s["text"] for s in line["spans"]).strip()
            if words:
                x0, y0, x1, y1 = line["bbox"]
                out.append(Label(words, Box(x0, y0, x1, y1)))
    return out


def page_labels(page: Any, region: Box) -> list[Label]:
    """The text layer, plus OCR of the page's pictures."""
    return text_labels(page, region) + ocr_labels(page, region)


def drawing_regions(page: Any) -> list[Box]:
    """Clusters of vector drawings (circuit diagrams, schematics)."""
    try:
        found = [Box(r.x0, r.y0, r.x1, r.y1) for r in page.cluster_drawings()]
    except (ValueError, RuntimeError):
        return []
    big = Box(*page.rect).area * 0.9   # a slide's frame isn't a figure
    return [r for r in found if 0 < r.area < big]


def base_region(page: Any, boxes: Sequence[Box], hint: Box | None) -> Box:
    """The figure the found labels sit on: the hint (page fractions → points) if given, else the picture or drawing
    most of them are on. Two pictures side by side stay apart (L11's photo and cutaway), and a piece of vector
    drawing joins only if it doesn't bring another picture with it (L03's frame around both the interferometer and
    Michelson's portrait)."""
    page_box = Box(*page.rect)
    if hint is not None:
        w, h = page_box.x1 - page_box.x0, page_box.y1 - page_box.y0
        return Box(hint.x0 * w, hint.y0 * h, hint.x1 * w, hint.y1 * h)
    pics, drawings = pictures(page), drawing_regions(page)
    near = [r for r in pics + drawings if any(r.pad(40).overlaps(b) for b in boxes)]
    if not near:
        return boxes[0]
    base = max(near, key=lambda r: sum(r.pad(40).overlaps(b) for b in boxes) * 1e9 - r.area)   # tightest wins
    others = [p for p in pics if not p.overlaps(base)]
    for r in drawings:
        if r in near and r.overlaps(base) and not any(r.overlaps(p) for p in others):
            base = base.union(r)
    return base


def choose_crop(page: Any, boxes: Sequence[Box], hint: Box | None, pad: float) -> Box:
    """The figure, grown to take in its labels (callouts often sit outside the drawing)."""
    crop = base_region(page, boxes, hint)
    for b in boxes:
        crop = crop.union(b)
    return crop.pad(pad).clamp(Box(*page.rect))


def relative(box: Box, crop: Box, pad: float) -> Box:
    w, h = crop.x1 - crop.x0, crop.y1 - crop.y0
    b = box.pad(pad)
    return Box((b.x0 - crop.x0) / w, (b.y0 - crop.y0) / h, (b.x1 - crop.x0) / w, (b.y1 - crop.y0) / h).clamp(
        Box(0, 0, 1, 1))


def occlusion_field(groups: Sequence[Sequence[Box]]) -> str:
    """Anki's image-occlusion cloze: one card per group (a label and any repeats of it), every other box masked too
    ("hide all, guess one")."""
    def f(x: float) -> str:
        return f"{x:.4f}".rstrip("0").rstrip(".") or "0"
    return "<br>".join(
        f"{{{{c{i}::image-occlusion:rect:left={f(b.x0)}:top={f(b.y0)}:width={f(b.x1 - b.x0)}:height={f(b.y1 - b.y0)}"
        ":oi=1}}"
        for i, group in enumerate(groups, 1) for b in group)


def render(page: Any, crop: Box, max_px: int) -> tuple[bytes, str]:
    """The crop at up to max_px on its long side, as PNG or JPEG, whichever is smaller (a diagram is small as PNG, a
    photo as JPEG)."""
    long_side = max(crop.x1 - crop.x0, crop.y1 - crop.y0)
    zoom = min(4.0, max_px / long_side)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=pymupdf.Rect(crop.x0, crop.y0, crop.x1, crop.y1),
                          alpha=False)
    png, jpg = pix.tobytes("png"), pix.tobytes("jpeg", jpg_quality=82)
    return (png, "png") if len(png) <= len(jpg) else (jpg, "jpg")


def resolve(pdf: bytes, page_number: int, hide: Sequence[str], hint: Sequence[float] | None = None, *,
            max_px: int = 1200, pad: float = 6.0, labeler: Labeler = page_labels,
            retries: Sequence[Labeler] = RETRIES) -> Figure | None:
    """The figure on a page (1-based) with the named labels hidden, or None when none of them can be found. Labels
    still missing after `labeler` get each of `retries` in turn, which only ever adds the ones it finds."""
    doc: Any = pymupdf.open(stream=pdf, filetype="pdf")  # pyright: ignore[reportUnknownMemberType]
    try:
        if not 1 <= page_number <= doc.page_count:
            return None
        page = doc[page_number - 1]
        hint_box = Box(*hint) if hint is not None and len(hint) == 4 else None
        whole = Box(*page.rect)
        region = whole if hint_box is None else Box(hint_box.x0 * whole.x1, hint_box.y0 * whole.y1,
                                                    hint_box.x1 * whole.x1, hint_box.y1 * whole.y1)
        labels = labeler(page, region)
        found = find_labels(labels, hide)
        for retry in retries:
            missing = [w for w in hide if w not in found]
            if not missing:
                break
            found.update(find_labels(merged(labels, retry(page, region)), missing))
        if not found:
            return None
        # Only labels on (or beside) the figure most of them point to: 'Commutators' on L11's photo isn't the
        # cutaway's 'Commutator' next to it
        base = base_region(page, [lab.box for labs in found.values() for lab in labs], hint_box)
        found = {k: [lab for lab in v if base.pad(40).overlaps(lab.box)] for k, v in found.items()}
        found = {k: v for k, v in found.items() if v}
        if not found:
            return None
        crop = choose_crop(page, [lab.box for labs in found.values() for lab in labs], hint_box, pad)
        data, ext = render(page, crop, max_px)
        boxes = [[relative(lab.box, crop, pad / 2) for lab in found[w]] for w in hide if w in found]
        name = f"mn_fig_{hashlib.sha256(data).hexdigest()[:20]}.{ext}"
        return Figure(name, data, occlusion_field(boxes), crop, [w for w in hide if w in found],
                      [w for w in hide if w not in found])
    finally:
        doc.close()


def image_field(filename: str) -> str:
    return f'<img src="{filename}">'


def attach(con: sqlite3.Connection, pdf: bytes, doc_id: int, cards: list[CardIn], config: dict[str, Any],
           ocr: bool = True) -> tuple[list[CardIn], list[dict[str, str]]]:
    """Resolve each M-Occlusion card's figure from the lecture PDF: crop the image, keep it in the Ledger, and fill
    Image and Occlusion. Labels it can't find leave the card waiting for Aman (a question says which); a card with
    none found, past the lecture's figure limit, or written while figure cards are off is skipped, with why."""
    out: list[CardIn] = []
    skipped: list[dict[str, str]] = []
    pictures: set[tuple[int, str]] = set()
    labeler: Labeler = page_labels if ocr else text_labels
    for card in cards:
        spec = card.figure
        if card.note_type != OCCLUSION or spec is None or spec.page is None:   # a photo's is attach_photos'
            out.append(card)
            continue
        page = spec.page
        what = card.fields.get("Header", "") or f"figure on slide {page}"
        if not config.get("enabled"):
            skipped.append({"what": what, "why": "figure cards are off (config/figures.yaml)"})
            continue
        fig = resolve(pdf, page, spec.hide, spec.crop, max_px=int(config.get("max_px", 1200)), labeler=labeler,
                      retries=RETRIES if ocr else ())
        if fig is None:
            skipped.append({"what": what, "why": f"none of {spec.hide} found on slide {page}"})
            continue
        key = (page, fig.filename)
        if key not in pictures and len(pictures) >= int(config.get("max_per_lecture", 2)):
            skipped.append({"what": what, "why": f"past the lecture's {config.get('max_per_lecture', 2)} figures"})
            continue
        pictures.add(key)
        save(con, fig, doc_id, page)
        question = card.question
        if fig.missing:
            question = (f"Couldn't find {', '.join(repr(m) for m in fig.missing)} on slide {page}, so only "
                        f"{', '.join(repr(f) for f in fig.found)} are hidden. Keep it?")
        out.append(card.model_copy(update={
            "fields": {**card.fields, "Image": image_field(fig.filename), "Occlusion": fig.occlusion},
            "figure": None, "question": question}))
    return out, skipped


def save(con: sqlite3.Connection, fig: Figure, doc_id: int, page: int, origin: str = "slide") -> None:
    """Keep the image in the Ledger until its card is written (and for the review page meanwhile)."""
    con.execute("INSERT INTO figure_file (filename, data, doc_id, page, crop_json, created_at, origin)"
                " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (filename) DO NOTHING",
                (fig.filename, fig.data, doc_id, page, f"[{fig.crop.x0}, {fig.crop.y0}, {fig.crop.x1}, {fig.crop.y1}]",
                 now(), origin))


# ---------- photos (docs/figures-plan.md, "Photos"; Aman, 2026-11-07) ----------
#
# A photo has no printed labels to find, so its card names each region and gives its box. The pipeline prints each
# name as a tag on its part, outlines the part, and hides the tags: on the back the tag shows the name, just as a
# slide's revealed label does. Uploads are re-encoded (EXIF, GPS included, never survives) and scaled down.

PHOTO_PX = 1600         # an uploaded photo's long side: dense racks need it on the iPad
TAG_FILL = (1.0, 1.0, 1.0)
TAG_INK = (0.05, 0.05, 0.1)
OUTLINE = (1.0, 0.72, 0.1)


def _pixels(data: bytes) -> Any:
    return pymupdf.Pixmap(data)  # pyright: ignore[reportUnknownMemberType]


def size(data: bytes) -> tuple[int, int]:
    """An image's width and height in pixels."""
    pix = _pixels(data)
    return int(pix.width), int(pix.height)


def ingest(data: bytes, crop: Sequence[float] | None = None, max_px: int = PHOTO_PX) -> Figure:
    """An uploaded photo, cropped (fractions of the image: leave a person out, or pick one part of a bench), scaled
    to at most max_px on its long side, and re-encoded as JPEG, which drops its EXIF. Same photo and crop, same file."""
    pix: Any = _pixels(data)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)  # pyright: ignore[reportUnknownMemberType]
    if pix.colorspace is None or pix.colorspace.n != 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)  # pyright: ignore[reportUnknownMemberType]
    w, h = int(pix.width), int(pix.height)
    box = Box(0, 0, 1, 1) if crop is None else Box(*crop)
    if not (0 <= box.x0 < box.x1 <= 1 and 0 <= box.y0 < box.y1 <= 1):
        raise ValueError("crop must be [x0, y0, x1, y1] fractions of the image, x0 < x1, y0 < y1")
    clip = Box(round(box.x0 * w), round(box.y0 * h), round(box.x1 * w), round(box.y1 * h))
    doc: Any = pymupdf.open()  # pyright: ignore[reportUnknownMemberType]
    page: Any = doc.new_page(width=w, height=h)
    page.insert_image(page.rect, pixmap=pix)
    long_side = max(clip.x1 - clip.x0, clip.y1 - clip.y0)
    zoom = min(1.0, max_px / long_side)
    out = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=pymupdf.Rect(clip.x0, clip.y0, clip.x1, clip.y1),
                          alpha=False)
    jpg = bytes(out.tobytes("jpeg", jpg_quality=85))
    doc.close()
    return Figure(f"mn_fig_{hashlib.sha256(jpg).hexdigest()[:20]}.jpg", jpg, "", box)


def printable(label: str) -> bool:
    """The tag font (Helvetica) covers Latin-1: 'Delay box', 'SHV', '³²Ar', 'µs'; not 'Ω' or 'π'."""
    try:
        label.encode("latin-1")
    except UnicodeEncodeError:
        return False
    return True


PhotoRegion = tuple[str, Sequence[float], Sequence[float] | None]   # label, part box, tag box (fractions)


def text_width(label: str, size: float) -> float:
    return float(pymupdf.get_text_length(label, fontname="helv", fontsize=size))  # pyright: ignore[reportUnknownMemberType]


def labelled(photo: bytes, regions: Sequence[PhotoRegion]) -> Figure:
    """The photo with each region outlined and its name printed as a tag, and the Occlusion field that hides the tags
    (one card per region, "hide all, guess one"). A region's tag goes where it says (over the part's own name plate,
    which the mask then hides too), else at the part's top-left corner, moved down past any tag already there."""
    pix = _pixels(photo)
    w, h = float(pix.width), float(pix.height)
    doc: Any = pymupdf.open()  # pyright: ignore[reportUnknownMemberType]
    page: Any = doc.new_page(width=w, height=h)
    page.insert_image(page.rect, stream=photo)
    size = max(10.0, round(0.024 * max(w, h), 1))
    line = max(1.5, 0.0025 * max(w, h))
    tags: list[Box] = []
    for _label, b, _t in regions:
        part = Box(b[0] * w, b[1] * h, b[2] * w, b[3] * h)
        page.draw_rect(pymupdf.Rect(part.x0, part.y0, part.x1, part.y1), color=OUTLINE, width=line)
    for label, b, t in regions:
        part = Box(b[0] * w, b[1] * h, b[2] * w, b[3] * h)
        if t is not None:
            tag = Box(t[0] * w, t[1] * h, t[2] * w, t[3] * h)
            fits = min(size, (tag.y1 - tag.y0) * 0.7, (tag.x1 - tag.x0) * 0.9 / max(1.0, text_width(label, 1.0)))
        else:
            fits = size
            width, height = text_width(label, fits) + 0.6 * fits, fits * 1.55
            x0, y0 = min(max(0.0, part.x0 + line), w - width), min(max(0.0, part.y0 + line), h - height)
            tag = Box(x0, y0, x0 + width, y0 + height)
            while (hit := next((o for o in tags if o.overlaps(tag)), None)) is not None and hit.y1 + height <= h:
                tag = Box(tag.x0, hit.y1 + line, tag.x1, hit.y1 + line + height)
        if not tag.overlaps(part):
            # A tag set beside its part (so the part itself stays visible) points at it: the outlines alone don't
            # say which mask goes with which part
            tx, ty = (part.x0 + part.x1) / 2, (part.y0 + part.y1) / 2
            near_tag = (min(max(tx, tag.x0), tag.x1), min(max(ty, tag.y0), tag.y1))
            near_part = (min(max(near_tag[0], part.x0), part.x1), min(max(near_tag[1], part.y0), part.y1))
            page.draw_line(near_tag, near_part, color=OUTLINE, width=line)
        page.draw_rect(pymupdf.Rect(tag.x0, tag.y0, tag.x1, tag.y1), color=OUTLINE, fill=TAG_FILL, width=line * 0.6)
        tx = tag.x0 + ((tag.x1 - tag.x0) - text_width(label, fits)) / 2
        ty = (tag.y0 + tag.y1) / 2 + fits * 0.35
        page.insert_text((tx, ty), label, fontname="helv", fontsize=fits, color=TAG_INK)
        tags.append(tag)
    out = page.get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=False)
    jpg = bytes(out.tobytes("jpeg", jpg_quality=85))
    doc.close()
    whole = Box(0, 0, w, h)
    # One card per name: three identical logic units share a label, so all three hide on its card (and a twin's
    # printed plate never gives the answer away), as a slide's label printed twice does
    names = list(dict.fromkeys(label for label, _b, _t in regions))
    groups = [[relative(t, whole, 1.0) for (label, _b, _t), t in zip(regions, tags, strict=True) if label == name]
              for name in names]
    return Figure(f"mn_fig_{hashlib.sha256(jpg).hexdigest()[:20]}.jpg", jpg, occlusion_field(groups),
                  Box(0, 0, 1, 1), names)


def front_image(filename: str) -> str:
    """A visual ID card's picture, under its Front's words; sized inline, since templates change only on Desktop."""
    return f'<br><img src="{filename}" style="max-width:100%;max-height:60vh">'


def attach_photos(con: sqlite3.Connection, cards: list[CardIn]) -> tuple[list[CardIn], list[dict[str, str]]]:
    """Resolve cards that name an uploaded photo: an M-Occlusion card's `figure.image` with its regions, and an
    M-Basic card's `image`. Slide figures pass through for `attach`. A photo that was never uploaded, or a name the
    tag font can't print, skips its card with why."""
    out: list[CardIn] = []
    skipped: list[dict[str, str]] = []
    for card in cards:
        spec = card.figure
        if card.note_type == OCCLUSION and spec is not None and spec.image is not None:
            what = card.fields.get("Header", "") or "photo figure"
            photo = load(con, spec.image)
            if photo is None:
                skipped.append({"what": what, "why": f"{spec.image} isn't uploaded (POST /figures first)"})
                continue
            if bad := [r.label for r in spec.regions if not printable(r.label)]:
                skipped.append({"what": what, "why": f"the tag font can't print {bad}: spell them in Latin letters"})
                continue
            fig = labelled(photo, [(r.label, r.box, r.tag) for r in spec.regions])
            save(con, fig, 0, 0, "labelled")
            out.append(card.model_copy(update={
                "fields": {**card.fields, "Image": image_field(fig.filename), "Occlusion": fig.occlusion},
                "figure": None}))
        elif card.image is not None:
            if load(con, card.image) is None:
                skipped.append({"what": card.fields.get("Front", "")[:80] or "photo card",
                                "why": f"{card.image} isn't uploaded (POST /figures first)"})
                continue
            out.append(card.model_copy(update={
                "fields": {**card.fields, "Front": card.fields.get("Front", "") + front_image(card.image)},
                "image": None}))
        else:
            out.append(card)
    return out, skipped


def filenames_in(fields: dict[str, str]) -> list[str]:
    """Every figure file a note's fields show: an occlusion's Image, a visual card's photo."""
    return list(dict.fromkeys(m[1] for v in fields.values()
                              for m in re.finditer(r'src="(mn_fig_[0-9a-f]+\.(?:png|jpg))"', v)))


def load(con: sqlite3.Connection, filename: str) -> bytes | None:
    row = con.execute("SELECT data FROM figure_file WHERE filename = ?", (filename,)).fetchone()
    return bytes(row["data"]) if row is not None else None


def filename_in(image: str) -> str | None:
    m = re.search(r'src="(mn_fig_[0-9a-f]+\.(?:png|jpg))"', image)
    return m[1] if m else None
