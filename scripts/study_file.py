"""Study materials in Paperless, from the laptop (materials.py; the study zone's buttons and lists come from these).

    uv run scripts/study_file.py file  PDF --course MATH309 --role cheat-sheet --exam Final --title "MATH 309 Final Cheat Sheet"
    uv run scripts/study_file.py file  PDF --course PHYS207 --role cram-sheet --exam Final --title "…" --ai
    uv run scripts/study_file.py version DOC PDF [--label "fixed the Fourier line"]
    uv run scripts/study_file.py mark  DOC --role formula-sheet [--exam "Exam II"]
    uv run scripts/study_file.py list  [--course PHYS207] [--exam Final]
    uv run scripts/study_file.py sync

- `file` files a PDF as a study material: a Reference document with the course, semester, coursework, and TAMU tags
  (plus ai-generated and correspondent Claude with --ai) and its Study and Exam fields. If a material with the same
  course, role, exam, and title is already filed, the PDF becomes its **new version** instead, so its id and every
  link to it stay (--new files a separate document). The same PDF sent twice changes nothing.
- `version` adds a new version to a document by id: the path for a sheet edited by hand (recompile the LaTeX, then
  this). Paperless's own "Upload new version" on the document's page does the same.
- `mark` says what a document already in Paperless is, and which exam it's for.
- `list` shows what /study shows: per course, the next exam's sheet and cram sheet, and every material by role.
- `sync` rebuilds the index now (the poll does it every 5 minutes).

Roles: formula-sheet (handed out in the room), cheat-sheet (his own carry-in), cram-sheet (a last look), study-set,
practice, key, review, reference (anything else to keep at hand; a provided sheet explained).

Tokens never leave the host: the requests run there with `$(cat secrets/…)`, over ssh (memory: obelisk-access).
"""

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

HOST = "obelisk"
HOME = "~/helios/mnemosyne"
API = "http://<obelisk>:8110"
ROLES = ("formula-sheet", "cheat-sheet", "cram-sheet", "study-set", "practice", "key", "review", "reference")


def ssh(command: str) -> str:
    # stdin closed: ssh would otherwise read a calling shell loop's input (`while read …; do study_file.py …`)
    out = subprocess.run(["ssh", "-o", "BatchMode=yes", HOST, command], capture_output=True, text=True,
                         encoding="utf-8", check=True, stdin=subprocess.DEVNULL)
    return out.stdout


def curl(token: str, args: str) -> Any:
    out = ssh(f"cd {HOME} && T=$(cat secrets/{token}) && curl -sS --max-time 900 -H \"Authorization: Bearer $T\" {args}")
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        sys.exit(f"the api said: {out[:500]}")


def send(pdf: Path, fields: dict[str, Any], path: str = "/study/materials") -> Any:
    if not pdf.is_file():
        sys.exit(f"no such file: {pdf}")
    remote = f"/tmp/study-{abs(hash(pdf.resolve())) % 10**8}.pdf"
    subprocess.run(["scp", "-q", str(pdf), f"{HOST}:{remote}"], check=True, stdin=subprocess.DEVNULL)
    form = " ".join(f"--form-string {shlex.quote(f'{k}={v}')}" for k, v in fields.items() if v is not None)
    name = shlex.quote(f"file=@{remote};filename={pdf.name};type=application/pdf")
    try:
        return curl("approve_token", f"-X POST -F {name} {form} {shlex.quote(API + path)}")
    finally:
        ssh(f"rm -f {remote}")


def show(out: Any) -> None:
    print(json.dumps(out, indent=2, ensure_ascii=False))


def listing(course: str | None, exam: str | None) -> None:
    q = "&".join(f"{k}={v}" for k, v in (("course", course), ("exam", exam)) if v)
    data = curl("propose_token", shlex.quote(f"{API}/study/materials" + (f"?{q}" if q else "")))
    print(f"(indexed {data.get('synced_at')})")
    for code, c in data["courses"].items():
        exam_ = (c.get("exam") or {}).get("title") or "no exam ahead"
        print(f"\n{code} · {exam_} · sheet rule: {c.get('sheet_rule') or '?'}")
        sheet, cram = c.get("sheet"), c.get("cram")
        print("  Sheet: " + (f"#{sheet['doc']} {sheet['label']} ({sheet['why']})" if sheet else "-"))
        print("  Cram:  " + (f"#{cram['doc']} {cram['label']}" if cram else "-"))
        for g in c.get("groups") or []:
            for i in g["items"]:
                print(f"  {g['role']:<13} #{i['doc']:<5} {i['label']}" + (f"  (v{i['versions']})" if i["versions"] > 1 else ""))
        rest = sum(len(g["items"]) for g in c.get("earlier") or [])
        if rest:
            print(f"  … and {rest} from other exams / graded work")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]  # titles carry '·' and '–'
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("file")
    f.add_argument("pdf", type=Path)
    f.add_argument("--course", required=True)
    f.add_argument("--role", required=True, choices=ROLES)
    f.add_argument("--title", required=True)
    f.add_argument("--exam")
    f.add_argument("--ai", action="store_true", help="Claude wrote it (tag ai-generated, correspondent Claude)")
    f.add_argument("--new", action="store_true", help="a separate document even if the same material is filed")
    f.add_argument("--label", help="a version label, when it becomes a new version")
    f.add_argument("--semester", help="the semester tag for an earlier course's material (e.g. Spring-26)")
    v = sub.add_parser("version")
    v.add_argument("doc", type=int)
    v.add_argument("pdf", type=Path)
    v.add_argument("--label")
    mk = sub.add_parser("mark")
    mk.add_argument("doc", type=int)
    mk.add_argument("--role", choices=ROLES)
    mk.add_argument("--exam")
    ls = sub.add_parser("list")
    ls.add_argument("--course")
    ls.add_argument("--exam")
    sub.add_parser("sync")
    a = ap.parse_args()
    if a.cmd == "file":
        show(send(a.pdf, {"course": a.course, "role": a.role, "title": a.title, "exam": a.exam,
                          "ai": "true" if a.ai else None, "new": "true" if a.new else None, "label": a.label,
                          "semester": a.semester}))
    elif a.cmd == "version":
        # the role is kept as it is: send the one it has (the api needs one), found from the index
        data = curl("propose_token", shlex.quote(f"{API}/study/materials"))
        found = [i for c in data["courses"].values() for g in [*(c.get("groups") or []), *(c.get("earlier") or [])]
                 for i in g["items"] if i["doc"] == a.doc]
        if not found:
            sys.exit(f"document {a.doc} isn't a study material yet: `mark` it first")
        i = found[0]
        course = next(code for code, c in data["courses"].items()
                      if any(x["doc"] == a.doc for g in [*(c.get("groups") or []), *(c.get("earlier") or [])] for x in g["items"]))
        show(send(a.pdf, {"course": course, "role": i["role"] if i["role"] != "graded" else "reference",
                          "title": i["title"], "doc_id": a.doc, "label": a.label}))
    elif a.cmd == "mark":
        body = json.dumps({k: v for k, v in (("role", a.role), ("exam", a.exam)) if v is not None})
        show(curl("approve_token", f"-X PATCH -H 'Content-Type: application/json' -d {shlex.quote(body)} "
                                   f"{shlex.quote(f'{API}/study/materials/{a.doc}')}"))
    elif a.cmd == "list":
        listing(a.course, a.exam)
    elif a.cmd == "sync":
        show(curl("approve_token", f"-X POST {shlex.quote(API + '/study/sync')}"))


if __name__ == "__main__":
    main()
