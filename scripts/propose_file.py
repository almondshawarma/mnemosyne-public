#!/usr/bin/env python3
"""Propose a card payload from a file: what an unpack (or any local session) runs instead of retyping the JSON
into the MCP tool, where TeX backslashes get lost.

    python scripts/propose_file.py payload.json [--origin chat] [--url http://<obelisk>:8110]

It POSTs {"payload": …, "origin": …} to the api's /inbox over Tailscale with the propose token, which only ever
holds cards for Aman's review (invariant 7). The token is read from a file Aman creates himself
(~/.config/mnemosyne/propose_token, or --token-file / MNEMOSYNE_PROPOSE_TOKEN_FILE). It is never printed.

Prints batch_id, held, created, duplicates and every invalid card with its problems. Exit status: 0 when every card
was taken, 1 when any came back invalid, 2 when nothing could be sent. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

URL = "http://<obelisk>:8110"   # the api, tailnet only (docs/deploy.md)
TOKEN_FILE = Path.home() / ".config" / "mnemosyne" / "propose_token"


def loose_mode(path: Path) -> bool:
    """Group or others can read it. Not asked on Windows, nor on a Windows drive seen from WSL (/mnt/c/…): there
    the mode bits are made up (always 777) and the ACL that icacls set is what counts, so the warning would always
    fire and say nothing (2026-11-06)."""
    if os.name != "posix" or re.match(r"^/mnt/[a-z]/", str(path.resolve())):
        return False
    return bool(path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO))


def read_token(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"no token file at {path}: Aman creates it once (scripts/propose_file.py's PR has the steps)")
    if loose_mode(path):
        print(f"warning: {path} is readable by others; chmod 600 it", file=sys.stderr)
    raw = path.read_bytes()
    # Windows PowerShell 5.1's `>` writes UTF-16 with a BOM; Notepad may add a UTF-8 BOM. Either way, the token.
    token = (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")).strip()
    if not token:
        raise SystemExit(f"{path} is empty")
    return token


def send(url: str, token: str, payload: dict[str, Any], origin: str, timeout: float) -> dict[str, Any]:
    body = json.dumps({"payload": payload, "origin": origin}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"{url.rstrip('/')}/inbox", data=body, method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out: dict[str, Any] = json.loads(r.read().decode("utf-8"))
        return out


def report(out: dict[str, Any], n: int) -> str:
    lines = [f"batch_id: {out.get('batch_id')}  status: {out.get('status')}"
             + ("  (already proposed: nothing changed)" if out.get("already_proposed") else ""),
             (f"cards: {n} sent, {out.get('created', 0)} created, {out.get('held', 'n/a')} held for review, "
              f"{out.get('duplicates', 0)} duplicates, {len(out.get('invalid') or [])} invalid")]
    for item in out.get("invalid") or []:
        lines.append(f"  invalid card {item.get('index')}: " + "; ".join(map(str, item.get("problems") or [])))
    for reason, count in (out.get("reasons") or {}).items():
        lines.append(f"  held: {count} × {reason}")
    for skip in out.get("skipped") or []:
        lines.append(f"  skipped: {skip}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # pyright: ignore[reportAttributeAccessIssue]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("payload", type=Path, help='the payload JSON: {"source": …, "cards": […]}')
    ap.add_argument("--origin", default="chat")
    ap.add_argument("--url", default=os.environ.get("MNEMOSYNE_URL", URL))
    ap.add_argument("--token-file", type=Path, default=Path(os.environ.get("MNEMOSYNE_PROPOSE_TOKEN_FILE", TOKEN_FILE)))
    ap.add_argument("--timeout", type=float, default=120, help="seconds; the checks can take a minute")
    args = ap.parse_args(argv)

    doc = json.loads(args.payload.read_text(encoding="utf-8"))
    payload = {"source": doc["source"], "cards": doc["cards"]}
    token = read_token(args.token_file)
    try:
        out = send(args.url, token, payload, args.origin, args.timeout)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        print(f"HTTP {e.code} from {args.url}/inbox: {detail}", file=sys.stderr)
        return 2
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"couldn't reach {args.url} (on the tailnet?): {e}", file=sys.stderr)
        return 2
    print(report(out, len(payload["cards"])))
    return 1 if out.get("invalid") else 0


if __name__ == "__main__":
    sys.exit(main())
