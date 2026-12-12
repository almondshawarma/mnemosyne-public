# The source watch (metis D-024, built 2026-12-04)

**Tier 1** (metis D-025): a Helios service Aman relies on. It never writes to Anki by itself, so a wrong alarm
can cost him some time, but it can't hurt his collection. Go up to tier 2 if it ever acts on a card without his tap.

> **Need and acceptance check: drafted by Claude, not yet reviewed by Aman** (he said "you draft",
> 2026-12-04). Review them at ED1, when you write requirements for plateau-ioc, as a second worked example.

## Need

Aman needs to know, within days, when a source his cards rest on changes (a regulation, a standard, an exam
spec, a number that drifts), and which of his cards it touches, so he never keeps rehearsing something that
stopped being true. It must not cost him attention while nothing has changed.

## Acceptance check

| ID | Check | How it's verified |
|---|---|---|
| A1 | Every source in metis `exercises/design/SOURCES.md`'s watch table, the 13 CFR parts and the 4 Texas DSHS rules are registered in `config/watch.yaml`, each with a detector, an interval and a baseline version | Test: `test_every_t14_source_is_registered` |
| A2 | A change is on Telegram within the source's interval plus one day (a daily source within 26 h). The job runs daily at 05:00 Chicago | Inspection: the scheduler job; Test: a changed source queues one outbox item |
| A3 | The notice names the changed sections and lists every card tagged with a changed section (`src::book::<slug>::s…`, its subsections, and the source's whole-book tags) or with the source's `watch::<key>` tag, and no other card | Test: two versions of a fixture, one section changed |
| A4 | No false alarms: a failed poll (timeout, 4xx/5xx, a page whose pattern stopped matching) or a re-served file with the same bytes never raises a change. Three failures in a row show in the weekly audit, never on Telegram | Tests: failed poll, same bytes with a new ETag |
| A5 | Nothing reaches Anki without Aman's tap. *Still true* changes nothing; *edit* rewrites the note in place (history kept); *retire* adds the tag `watch::retired` for him to suspend on Desktop | Test: a run makes no anki-core write call |
| A6 | `dry_run` reports what would happen and changes nothing in the Ledger, Paperless or Anki | Test |
| A7 | It's polite: one request per source per run (conditional GET when the server offers ETag/Last-Modified), at least 1 s between requests to a host, a User-Agent that names no person | Inspection + test of the headers |
| A8 | The old version is kept: a source held in Paperless gets the new file as a new version (old ones stay); a source held in Calibre gets the new file staged in `media/sources/`, and the notice says how to add it | Test (Paperless); inspection |
| A9 | The weekly audit has a "sources" section: changes this week, undecided cards, failing sources, facts and reminders due | Test |
| A10 | Drifting facts (no pollable source) come due on their interval and show on `/review` and in the weekly audit until marked rechecked | Test |
| A11 | The deployed service sends one test Telegram message | Demonstration, on the homelab |

## Alternatives

| Option | For | Against |
|---|---|---|
| **In mnemosyne (chosen)** | Knows the `src::` and `watch::` tags, the Ledger, the Telegram outbox, `/review` and the weekly audit, so a change becomes card decisions in one place | It's one more job in the api |
| changedetection.io on the homelab | Mature page diffing with a UI | It knows nothing about sections or cards, it's another service to run, and it diffs whole pages, so it alarms on every redesign |
| A Hyperion job | Hyperion already crawls the web | It has no change watcher (checked 2026-12-04), and doesn't know the cards |

What would change the choice: other parts of Helios (Hestia, Car DAQ) needing the same watch. Then the detectors move
to a shared library and mnemosyne keeps the card side.

## How it fails, and what happens then

- **A source is down or slow:** it's logged, and tried again at the next due run. After three failures in a row,
  it's flagged in the weekly audit, and nothing goes to Telegram.
- **A site is redesigned** (the link or version pattern finds nothing): it counts as a failure, and never as a
  change. It gets the same flag.
- **The Paperless upload fails:** the change is still raised, and the notice says the copy wasn't kept.
- **anki-core is down:** the change is still raised, with "cards not listed yet", and the next run fills them in.
- **A real change missed** (the worst case): a source whose detector can't see its change (a paid standard, a
  login page) is a dated *reminder*, so at least a person looks on a schedule.

## Detectors, cheapest first

`ecfr` (eCFR's versions API: the part's latest amendment date, and the sections it changed) ·
`federal-register` (documents under a RIN, newest first) · `link` (the set of matching links on a page) ·
`file` (ETag/Last-Modified, then SHA-256 of the bytes) · `version` (the highest match of a pattern on a page) ·
`reminder` (no fetch; due on its interval).
