"""scripts/propose_file.py against a stub /inbox: what it sends, what it prints, and its exit status."""
import importlib.util
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("propose_file", ROOT / "scripts" / "propose_file.py")
assert spec and spec.loader
pf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pf)

TOKEN = "s3cret-propose"
BACKSLASHES = r"\(\frac{a}{b}\) and C:\path"


class Stub:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.reply: dict[str, Any] = {}
        self.status = 200


@pytest.fixture
def stub() -> Iterator[tuple[Stub, str]]:
    state = Stub()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state.requests.append({"path": self.path, "auth": self.headers["Authorization"], "body": body})
            out = json.dumps(state.reply).encode()
            self.send_response(state.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield state, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def files(tmp_path: Path) -> tuple[Path, Path]:
    token = tmp_path / "propose_token"
    token.write_text(TOKEN + "\n")
    payload = tmp_path / "payload.json"
    payload.write_text(json.dumps({"source": {"kind": "chat"}, "cards": [
        {"note_type": "M-Basic", "deck": "Core", "mode": "visual", "fields": {"Front": BACKSLASHES, "Back": "b"},
         "tags": ["type::fundamental"], "golden": "review-only keys are passed through"}]}), encoding="utf-8")
    return payload, token


def test_it_posts_the_file_unchanged_with_the_token_and_prints_the_batch(
        stub: tuple[Stub, str], files: tuple[Path, Path], capsys: pytest.CaptureFixture[str]) -> None:
    state, url = stub
    state.reply = {"batch_id": "abc123", "status": "pending", "created": 1, "held": 1, "duplicates": 0,
                   "invalid": [], "already_proposed": False, "reasons": {"dedupe_duplicate": 1}}
    payload, token = files
    assert pf.main([str(payload), "--url", url, "--token-file", str(token)]) == 0
    [req] = state.requests
    assert req["path"] == "/inbox" and req["auth"] == f"Bearer {TOKEN}"
    assert req["body"]["origin"] == "chat"
    assert req["body"]["payload"]["cards"][0]["fields"]["Front"] == BACKSLASHES, "backslashes survive"
    out = capsys.readouterr().out
    assert "batch_id: abc123" in out and "1 held for review" in out and TOKEN not in out


def test_any_invalid_card_exits_non_zero_and_says_why(
        stub: tuple[Stub, str], files: tuple[Path, Path], capsys: pytest.CaptureFixture[str]) -> None:
    state, url = stub
    state.reply = {"batch_id": "abc124", "status": "empty", "created": 0, "duplicates": 0, "already_proposed": False,
                   "invalid": [{"index": 0, "problems": ["not in config/topics.yaml: topic::computing::made-up"]}]}
    payload, token = files
    assert pf.main([str(payload), "--url", url, "--token-file", str(token), "--origin", "unpack"]) == 1
    assert state.requests[0]["body"]["origin"] == "unpack"
    assert "invalid card 0: not in config/topics.yaml: topic::computing::made-up" in capsys.readouterr().out


def test_an_http_error_exits_2_without_printing_the_token(
        stub: tuple[Stub, str], files: tuple[Path, Path], capsys: pytest.CaptureFixture[str]) -> None:
    state, url = stub
    state.status, state.reply = 401, {"detail": "missing or wrong token"}
    payload, token = files
    assert pf.main([str(payload), "--url", url, "--token-file", str(token)]) == 2
    captured = capsys.readouterr()
    assert "HTTP 401" in captured.err and TOKEN not in captured.err + captured.out


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig", "utf-8"])
def test_the_token_file_may_be_written_by_powershell_or_notepad(tmp_path: Path, encoding: str) -> None:
    path = tmp_path / "propose_token"
    path.write_bytes((TOKEN + "\r\n").encode(encoding))
    assert pf.read_token(path) == TOKEN


def test_no_permission_warning_on_a_windows_drive_seen_from_wsl(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pf.os, "name", "posix")
    monkeypatch.setattr(pf.Path, "resolve", lambda self: self)  # pyright: ignore[reportUnknownLambdaType]
    assert pf.loose_mode(Path("/mnt/c/Users/amans/.config/mnemosyne/propose_token")) is False


def test_a_missing_token_file_stops_before_sending(stub: tuple[Stub, str], files: tuple[Path, Path],
                                                   tmp_path: Path) -> None:
    state, url = stub
    with pytest.raises(SystemExit, match="no token file"):
        pf.main([str(files[0]), "--url", url, "--token-file", str(tmp_path / "nope")])
    assert state.requests == []
