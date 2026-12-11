"""Check my work from the iPad (docs/check-plan.md). C0 so far: the spike that measures the pieces.

A screenshot of a GoodNotes page arrives from the "Check" Shortcut. The spike keeps it (so the trigger tests can be
looked at), can hold its reply for a while (to find how long Shortcuts waits), and can send it to a gateway model and
time the transcription. Nothing here writes to the Ledger or to Anki.
"""

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pymupdf  # pyright: ignore[reportMissingTypeStubs]

from mnemosyne.generate.llm import LLM, image, text

MAX_PX = 1568              # the model reads at most this long edge; more only costs upload
MAX_BYTES = 25_000_000     # an iPad Pro screenshot is a few MB as PNG
SPIKE_ROUTES = ("check", "check_opus", "check_opus48")

TRANSCRIBE = """You read one page of a student's handwritten math or physics work (a GoodNotes screenshot on an iPad).
Transcribe it; do not judge or solve it. Reply with JSON only, no prose and no code fence:
{"problem": "the problem statement if it is on the page, else null",
 "course_guess": "a short guess at the subject, e.g. 'E&M: capacitors'",
 "lines": [{"n": 1, "latex": "the line as LaTeX, no $ delimiters", "confidence": 0.0}],
 "questions": ["anything he wrote that ends in '?'"],
 "unreadable": ["what you could not read, and where"]}
One entry per written line of work, top to bottom, in the order he wrote them. Confidence is how sure you are of the
reading (0-1), not of the math. Ignore the app's toolbar, page chrome, and printed headers."""


class CheckError(ValueError):
    pass


@dataclass(frozen=True)
class Fitted:
    jpeg: bytes
    width: int
    height: int
    src_width: int
    src_height: int
    src_format: str


def kind_of(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:2] == b"\xff\xd8":
        return "jpeg"
    if data[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1"):
        return "heic"
    return "unknown"


def fit(data: bytes, max_px: int = MAX_PX) -> Fitted:
    """The image as a JPEG whose long edge is at most max_px (never enlarged), alpha dropped."""
    fmt = kind_of(data)
    if fmt not in ("png", "jpeg"):
        raise CheckError(f"send a PNG or JPEG screenshot (got {fmt}, {len(data)} bytes)")
    if len(data) > MAX_BYTES:
        raise CheckError(f"image too large ({len(data)} bytes)")
    src: Any = pymupdf.Pixmap(data)
    if src.alpha:
        src = pymupdf.Pixmap(src, 0)
    w, h = int(src.width), int(src.height)
    scale = min(1.0, max_px / max(w, h))
    out: Any = src if scale >= 1.0 else pymupdf.Pixmap(src, max(1, round(w * scale)), max(1, round(h * scale)), None)
    return Fitted(bytes(out.tobytes("jpeg", jpg_quality=85)), int(out.width), int(out.height), w, h, fmt)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def keep(root: Path, data: bytes, fmt: str, now: datetime | None = None) -> Path:
    """Store the screenshot as sent, under spike/, named by time and content (the same image twice is one file)."""
    now = now or datetime.now(UTC)
    folder = root / "spike"
    folder.mkdir(parents=True, exist_ok=True)
    sha = digest(data)[:12]
    existing = [p for p in sorted(folder.glob(f"*-{sha}.*")) if p.suffix in (".png", ".jpg")]
    if existing:                   # the image itself, never one of its .<route>.json readings
        return existing[0]
    path = folder / f"{now:%Y%m%dT%H%M%SZ}-{sha}.{'jpg' if fmt == 'jpeg' else fmt}"
    path.write_bytes(data)
    return path


def parse_reply(raw: str) -> dict[str, Any] | None:
    """The model's JSON, tolerating a code fence; None when it isn't JSON."""
    s = raw.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else ""
        s = s.rsplit("```", 1)[0]
    try:
        out: Any = json.loads(s)
    except ValueError:
        return None
    return cast(dict[str, Any], out) if isinstance(out, dict) else None


async def transcribe(llm: LLM, route: str, jpeg: bytes) -> dict[str, Any]:
    """One gateway call: the page's lines, and how long the call took."""
    if route not in SPIKE_ROUTES:
        raise CheckError(f"route must be one of {', '.join(SPIKE_ROUTES)}")
    t0 = time.monotonic()
    raw = await llm.complete(route, TRANSCRIBE, [image(jpeg), text("Transcribe this page.")])
    seconds = round(time.monotonic() - t0, 2)
    parsed = parse_reply(raw)
    lines: list[Any] = (parsed or {}).get("lines") or []
    return {"route": route, "seconds": seconds, "json_ok": parsed is not None, "lines": len(lines),
            "reading": parsed if parsed is not None else raw[:2000]}


def upload_seconds(sent_at: str | None, now: datetime) -> float | None:
    """Seconds from the Shortcut's Current Date (ISO 8601, sent with the image) to the handler; None if unusable."""
    if not sent_at:
        return None
    try:
        sent = datetime.fromisoformat(sent_at.strip())
    except ValueError:
        return None
    if sent.tzinfo is None:
        return None
    return round((now - sent).total_seconds(), 2)


def headline(fitted: Fitted, upload_s: float | None, read: dict[str, Any] | None, waited: int) -> str:
    """The one line the Shortcut shows as its notification."""
    got = f"Got {fitted.src_width}x{fitted.src_height} {fitted.src_format}"
    parts = [got + (f" in {upload_s:.1f} s" if upload_s is not None else "")]
    if waited:
        parts.append(f"held {waited} s")
    if read is not None:
        parts.append(f"{read['route']}: {read['lines']} lines in {read['seconds']:.1f} s")
    return "; ".join(parts)
