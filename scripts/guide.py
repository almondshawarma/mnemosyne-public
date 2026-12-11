"""Publish a guide from docs/guides/<slug>/ (the mnemosyne-guide skill's last step), from the laptop.

    uv run scripts/guide.py publish docs/guides/qm-linalg --pdf ~/Downloads/qm_linear_algebra_guide.pdf
    uv run scripts/guide.py cards docs/guides/qm-linalg [--section 7]
    uv run scripts/guide.py decks docs/guides/qm-linalg

- `publish` sends guide.yaml and the PDF to POST /guides on the Obelisk: the PDF is filed in Paperless as an AI
  document (or replaces the guide's earlier copy, with the cards that link to it following), and the section decks
  build now. Without --pdf only the sections and their cards change. With --pdf it first runs guide_nav.py's
  navigation check (links resolve, outline and printed contents cover every section) and refuses a PDF that
  fails; --skip-nav-check overrides.
- `cards` proposes cards.json (cards written for the guide) to /inbox, each linked to the guide's document at the
  page its Source names. They wait for Aman's review like any session's cards; once written, each joins its section
  deck by its src::guide::<slug>::s<n> tag. `--section N` (repeatable) sends only that section's cards: use it
  when adding a section to a guide that's out, or the earlier cards land on /review again as duplicates.
- `decks` rebuilds the section decks now.
- `coverage` lists every card each section's deck can hold (an exam set: the exam's sections, their hooks, and
  Other), one per note: check that the document teaches each one in its section (mnemosyne-exam §5e).

Tokens never leave the host: the requests run there with `$(cat secrets/…)`, over ssh (memory: obelisk-access).
"""

import argparse
import io
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

HOST = "obelisk"
HOME = "~/helios/mnemosyne"
API = "http://<obelisk>:8110"


def ssh(command: str) -> str:
    out = subprocess.run(["ssh", "-o", "BatchMode=yes", HOST, command], capture_output=True, text=True,
                         encoding="utf-8", check=True)
    return out.stdout


def scp(local: Path, remote: str) -> None:
    subprocess.run(["scp", "-q", str(local), f"{HOST}:{remote}"], check=True)


def curl(token: str, args: str) -> str:
    return ssh(f"cd {HOME} && T=$(cat secrets/{token}) && curl -sS -H \"Authorization: Bearer $T\" {args}")


def manifest(folder: Path) -> dict[str, object]:
    data = yaml.safe_load((folder / "guide.yaml").read_text(encoding="utf-8"))
    return json.loads(json.dumps(data, default=str))   # dates (until:) as ISO strings


def publish(folder: Path, pdf: Path | None, decks: bool, nav_check: bool = True) -> dict[str, object]:
    m = manifest(folder)
    slug = str(m["slug"])
    if pdf is not None and nav_check:
        # A guide that ships with dead links, no outline or a stale contents page is hard to read offline,
        # and once it's in Paperless the reader trusts it. guide_nav.py says what each problem means.
        from guide_nav import check_navigation
        problems = check_navigation(pdf, m)
        if problems:
            sys.exit("refusing to publish: the PDF's navigation is broken\n  " + "\n  ".join(problems)
                     + "\n(a guide grown from PDF parts: uv run scripts/guide_nav.py assemble <folder>;"
                       " to publish anyway: --skip-nav-check)")
    with tempfile.TemporaryDirectory() as tmp:
        mpath = Path(tmp) / "manifest.json"
        mpath.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        scp(mpath, f"/tmp/guide-{slug}.json")
    fields = [f"manifest=</tmp/guide-{slug}.json", f"decks={'true' if decks else 'false'}"]
    if pdf is not None:
        scp(pdf, f"/tmp/guide-{slug}.pdf")
        fields.append(f"file=@/tmp/guide-{slug}.pdf;type=application/pdf")
    form = " ".join(f"-F {shlex.quote(f)}" for f in fields)   # `<` and `;` mean something to the remote shell
    try:
        out = curl("approve_token", f"--max-time 600 -X POST {shlex.quote(API + '/guides')} {form}")
    finally:
        ssh(f"rm -f /tmp/guide-{slug}.json /tmp/guide-{slug}.pdf")
    return json.loads(out)


def guide(slug: str) -> dict[str, object]:
    found = [g for g in json.loads(curl("propose_token", f"{API}/guides")) if g["slug"] == slug]
    if not found:
        sys.exit(f"no guide {slug!r} yet: publish it first")
    return found[0]


def select_sections(payload: dict[str, Any], slug: str, sections: list[int] | None) -> dict[str, Any]:
    """Keep only the cards tagged for ``sections`` (all cards when None). Adding a section to a guide
    that is already out: propose just its cards, or every earlier card is sent again and lands on
    /review as a duplicate."""
    if not sections:
        return payload
    tags = {f"src::guide::{slug}::s{n}" for n in sections}
    kept = [c for c in payload["cards"] if tags & set(c.get("tags", []))]
    if not kept:
        sys.exit(f"no card in cards.json carries {', '.join(sorted(tags))}")
    return {**payload, "cards": kept}


def cards(folder: Path, sections: list[int] | None = None) -> dict[str, object]:
    slug = str(manifest(folder)["slug"])
    g = guide(slug)
    if not g.get("link"):
        sys.exit("the guide has no document yet: publish it with --pdf first")
    payload = select_sections(json.loads((folder / "cards.json").read_text(encoding="utf-8")), slug, sections)
    for c in payload["cards"]:
        if c["fields"].get("SourceLink") == "{doc}":
            c["fields"]["SourceLink"] = g["link"]
    with tempfile.TemporaryDirectory() as tmp:
        body = Path(tmp) / "inbox.json"
        body.write_text(json.dumps({"payload": payload, "origin": f"guide:{slug}"}, ensure_ascii=False),
                        encoding="utf-8")
        scp(body, f"/tmp/guide-{slug}-cards.json")
    try:
        out = curl("propose_token", f"--max-time 600 -X POST -H 'Content-Type: application/json' "
                                    f"--data-binary @/tmp/guide-{slug}-cards.json {API}/inbox")
    finally:
        ssh(f"rm -f /tmp/guide-{slug}-cards.json")
    return json.loads(out)


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")   # deck names like "Schrödinger" on a Windows console
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["publish", "cards", "decks", "coverage"])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--no-decks", action="store_true")
    ap.add_argument("--skip-nav-check", action="store_true",
                    help="publish even if the PDF's links, outline or contents are broken (say why in the commit)")
    ap.add_argument("--section", type=int, action="append",
                    help="cards: propose only this section's cards (repeatable); use it when adding a section")
    a = ap.parse_args()
    if a.action == "publish":
        out = publish(a.folder, a.pdf.expanduser() if a.pdf else None, not a.no_decks, not a.skip_nav_check)
    elif a.action == "cards":
        out = cards(a.folder, a.section)
    elif a.action == "coverage":
        slug = str(manifest(a.folder)["slug"])
        for s in json.loads(curl("propose_token", f"--max-time 600 {API}/guides/{slug}/coverage")):
            print()
            print(f"== {s['deck']} ({s['notes']} notes)")
            for c in s["cards"]:
                r = "" if c["retrievability"] is None else f" R{c['retrievability']:.2f}"
                print(f"  {c['note_id']} {c['state']}{r} | {c['prompt'][:110]} -> {c['answer'][:70]}")
        return
    else:
        slug = str(manifest(a.folder)["slug"])
        out = json.loads(curl("approve_token", f"--max-time 600 -X POST {API}/guides/{slug}/decks"))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
