"""check.py C0: the spike that measures the iPad "Check" Shortcut's pieces."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pymupdf  # pyright: ignore[reportMissingTypeStubs]
import pytest
from fastapi.testclient import TestClient

from mnemosyne import check
from mnemosyne.api import create_app
from mnemosyne.config import Settings

ROOT = Path(__file__).resolve().parents[1]
PROPOSE = "p" * 43


def screenshot(w: int, h: int, alpha: bool = False) -> bytes:
    doc: Any = pymupdf.open()  # pyright: ignore[reportUnknownMemberType]
    page: Any = doc.new_page(width=w, height=h)
    page.insert_text((40, 60), "C = Q/V")
    return bytes(page.get_pixmap(alpha=alpha).tobytes("png"))


def test_fit_shrinks_to_the_long_edge_and_drops_alpha() -> None:
    f = check.fit(screenshot(2732, 2048, alpha=True), max_px=1568)
    assert (f.src_width, f.src_height, f.src_format) == (2732, 2048, "png")
    assert max(f.width, f.height) == 1568 and f.jpeg[:2] == b"\xff\xd8"


def test_fit_never_enlarges() -> None:
    f = check.fit(screenshot(800, 600))
    assert (f.width, f.height) == (800, 600)


def test_fit_refuses_what_it_cannot_read() -> None:
    with pytest.raises(check.CheckError, match="heic"):
        check.fit(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64)
    with pytest.raises(check.CheckError, match="unknown"):
        check.fit(b"%PDF-1.7 not an image")


def test_keep_names_by_time_and_content_and_stores_once(tmp_path: Path) -> None:
    data = screenshot(400, 300)
    at = datetime(2026, 11, 9, 23, 5, tzinfo=UTC)
    first = check.keep(tmp_path, data, "png", at)
    again = check.keep(tmp_path, data, "png", datetime(2026, 11, 10, tzinfo=UTC))
    assert first == again and first.name.startswith("20261109T230500Z-") and first.suffix == ".png"
    assert len(list((tmp_path / "spike").iterdir())) == 1
    first.with_name(f"{first.stem}.check.json").write_text("{}")      # a reading beside it
    assert check.keep(tmp_path, data, "png") == first


def test_parse_reply_tolerates_a_fence_and_rejects_prose() -> None:
    assert check.parse_reply('```json\n{"lines": []}\n```') == {"lines": []}
    assert check.parse_reply("Here is the page: ...") is None
    assert check.parse_reply("[1, 2]") is None


def test_upload_seconds_needs_a_zoned_time() -> None:
    now = datetime(2026, 11, 9, 23, 5, 3, tzinfo=UTC)
    assert check.upload_seconds("2026-11-09T17:05:01-06:00", now) == 2.0
    assert check.upload_seconds("2026-11-09T23:05:01Z", now) == 2.0
    assert check.upload_seconds("2026-11-09T23:05:01", now) is None
    assert check.upload_seconds("Nov 9, 2026 at 5:05 PM", now) is None
    assert check.upload_seconds(None, now) is None


class FakeLLM:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[tuple[str, int]] = []

    async def complete(self, route: str, system: str, content: list[dict[str, Any]]) -> str:
        self.calls.append((route, len(content)))
        return self.reply


def test_transcribe_times_one_call_and_counts_lines() -> None:
    llm = FakeLLM('{"problem": null, "lines": [{"n": 1, "latex": "C=Q/V", "confidence": 0.9}]}')
    out = asyncio.run(check.transcribe(llm, "check", b"\xff\xd8jpeg"))
    assert out["json_ok"] and out["lines"] == 1 and out["route"] == "check"
    assert llm.calls == [("check", 2)]


def test_transcribe_only_uses_the_check_routes() -> None:
    with pytest.raises(check.CheckError):
        asyncio.run(check.transcribe(FakeLLM("{}"), "lecture", b"\xff\xd8"))


def test_headline_is_one_line_for_the_notification() -> None:
    f = check.fit(screenshot(800, 600))
    read = {"route": "check", "lines": 7, "seconds": 12.34}
    assert check.headline(f, 1.24, read, 0) == "Got 800x600 png in 1.2 s; check: 7 lines in 12.3 s"
    assert check.headline(f, None, None, 45) == "Got 800x600 png; held 45 s"


def test_spike_endpoint_keeps_the_screenshot_and_answers_the_shortcut(tmp_path: Path) -> None:
    (tmp_path / "propose").write_text(PROPOSE)
    settings = Settings(ledger=tmp_path / "helios.db", repo=ROOT, propose_token_file=tmp_path / "propose",
                        check_dir=tmp_path / "check")
    client = TestClient(create_app(settings, core=None, schedule=False))
    files = {"file": ("shot.png", screenshot(2732, 2048), "image/png")}
    assert client.post("/check/spike", files=files).status_code == 401
    r = client.post("/check/spike", files=files, data={"sent_at": datetime.now(UTC).isoformat()},
                    headers={"Authorization": f"Bearer {PROPOSE}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["src"] == [2732, 2048] and max(body["sent"]) == 1568 and body["read"] is None
    assert body["title"].startswith("Got 2732x2048 png in ") and body["upload_s"] is not None
    assert (tmp_path / "check" / "spike" / body["kept"]).exists()
    bad = client.post("/check/spike", files={"file": ("x.heic", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64)},
                      headers={"Authorization": f"Bearer {PROPOSE}"})
    assert bad.status_code == 400 and "heic" in bad.json()["detail"]
