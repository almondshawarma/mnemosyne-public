# Deploying mnemosyne on the homelab

mnemosyne runs as its own compose project (`compose.yaml`), from a clone of this repo at `~/helios/mnemosyne`. It joins the `helios_default` network. That's how it reaches `helios-anki-sync` (as `anki-sync`), and how the Helios containers reach it, as `mnemosyne:8110`. On the host, port 8110 is published only on the tailnet IP.

| Service | What it does |
|---|---|
| `api` | FastAPI: `/inbox`, approvals, Telegram handlers, and the write job (which runs after each approval, and every day at 04:15) |
| `anki-core` | The vendored anki-sync-mcp (`services/anki-core`). It's the **only** thing on the server that writes to the collection. It keeps its own copy, and syncs to the sync server as Aman's user. |
| `anki-core-test`, `integration` | Profile `test`. The same thing, logged in as `mnemosyne-test` with its own volume. It never touches the real collection. |

How sync fits together: the iPhone (AnkiMobile), the laptop (Desktop), and anki-core are three clients of the self-hosted sync server. Each one owns its own copy (invariant 1). anki-core has no full-sync, schema, destructive, or admin tools (invariants 2, 3, 9).

## The first deployment

1. **Clone** (Claude): `git clone git@github.com:almondshawarma/mnemosyne.git ~/helios/mnemosyne`
2. **Secrets** (Aman, once): `cd ~/helios/mnemosyne && bash scripts/obelisk_secrets.sh`. It creates `secrets/` and `.env`, and adds `ANKI_SYNC_TEST_USER`, `MNEMOSYNE_APPROVE_TOKEN`, and `MNEMOSYNE_PROPOSE_TOKEN` to the Helios `.env`. It prints only file names.
3. **A test user on the sync server** (Claude): add `SYNC_USER2: ${ANKI_SYNC_TEST_USER}` to `anki-sync` in `~/helios/stack/docker-compose.yml` (with a backup, `docker-compose.yml.bak-mnemosyne`), then run `docker compose up -d anki-sync`. Sync is down for a few seconds.
4. **The integration test,** with the test user only:
   ```bash
   docker compose --profile test run --rm integration python scripts/integration_p2.py seed
   ```
   ```bash
   ANKI_BOOTSTRAP_MODE=download_if_empty docker compose --profile test up -d anki-core-test
   ```
   ```bash
   docker compose --profile test run --rm integration python scripts/integration_p2.py run
   ```
   ```bash
   docker compose --profile test down
   ```
5. **Back up the real sync data** before anki-core first logs in as Aman: `cp -a ~/helios/stack/anki-sync/data ~/helios/backups/anki-sync-data-$(date +%F)`.
6. **Start it:** `ANKI_BOOTSTRAP_MODE=download_if_empty docker compose up -d --build api anki-core`. On this first start, anki-core downloads the collection. It refuses to start if the server would need an upload.
   - Every start after that uses the default, `disabled`. `download_if_empty` refuses a collection that already has cards, so anki-core would keep crashing and restarting. That happened at the first anki-core rebuild, on 2026-09-26.
   - The saved sync login keeps syncing either way.
   - The test instance works the same way: put the variable in front of its first `up`.
7. **Helios hooks** (Claude, with `.bak` copies; Aman commits them when he reconciles homelab):
   - `helios-telegram`: every 30 s, it announces the batches from `GET /telegram/outbox` with their buttons, and forwards `mn|…` button presses to `POST /telegram/callback`.
   - `helios-mcp` (the one facing the cloud): `mnemosyne_propose_cards`, with the propose token.
   - `helios-mcp-local`: also `mnemosyne_approve_batch`, with the approve token.

## Day to day

- **P3's endpoints** (approve token):
  - `POST /pipeline/poll` runs a pass over Paperless now.
  - `POST /pipeline/document/{id}` processes one document (a backlog lecture, say).
  - `POST /exams/sync` reads the calendar again.
  - `POST /exams/map/{COURSE}` proposes an exam map from the syllabus, which I confirm in Telegram.
  - `GET /exams` lists the exams.
  - `POST /exams/decks` builds, refreshes, or removes the `~Exam::*` filtered decks now. It also runs by itself at 04:15, after the card write.
  - `POST /schedule/run` rebuilds `~Walk::New` and `~Walk::Due` and sets today-only new limits now (`?dry_run=true` writes nothing). `GET /schedule` is the measured load. Both run by themselves at 04:15, after the exam decks.
  - The leech doctor: `POST /leeches/run` diagnoses now (`?dry_run=true` only lists the candidates). `GET /leeches` lists the cases, and `POST /leeches/{id}/decision` is what the Leeches tab calls.
  - `POST /metrics/run` collects yesterday's metrics now. `POST /report/run` builds this week's report and returns it (`?deliver=true` sends it to Telegram within a minute).
- **The source watch** (approve token; `watch.py`, `config/watch.yaml`, docs/design/source-watch.md). It runs every day at
  05:00 Chicago time (`MNEMOSYNE_WATCH_AT`, and "" turns it off). It reads the web and the Ledger, and only writes to
  Anki when he taps Edit or Retire on /review's Sources tab.
  - `GET /sources` lists what's watched (each source's held version, last check, and failures) and the open changes.
  - `POST /sources/run` polls the sources that are due, now. `?only=<key>` polls one even when it isn't due, and
    `?dry_run=true` reports what would happen without writing anything.
  - `POST /sources/reviews/{id}/decision` takes `{"verdict": "keep" | "edit" | "retire", "fields": {…}}`.
  - `POST /sources/{key}/rechecked` closes a reminder or fact that's due.
  - `POST /sources/test` queues one test message to Telegram.
  - Retired cards are tagged `watch::retired`. Suspend them on Desktop (search `tag:watch::retired`).
  - New copies of sources kept in Calibre are staged in `~/helios/mnemosyne/media/sources/<key>/`.
- **The learner endpoints** (the propose token is enough, since they only read):
  - `GET /learner/profile` returns today's 04:15 snapshot (`?fresh=true` rebuilds it, which takes a few seconds).
  - `GET /learner/search?q=` searches cards by topic, with how well each is remembered.
  - `GET /learner/exams` and `GET /learner/stats`.
  - The MCP tools call these. After a hook change, run `python3 ops/helios-hooks/patch_helios_p4.py`, then `docker compose up -d --build mcp mcp-local` in `~/helios/stack`.
- **Graded work** (approve token): `POST /graded/{doc_id}` debriefs a returned exam or homework now, and `?again=true` does it again, say after adding a note in Paperless. `GET /graded` lists the debriefs. `POST /graded/{doc_id}/score` with `{"earned": 41, "possible": 50}` sets the real score when the scan can't show all of it. `POST /mistakes/{id}/decision` takes `{"action": "confirm" | "wrong" | "fixed" | "reopen", "note": "…"}`.
- **Readings** (approve token):
  - `GET /readings` is the Read tab: books, scans waiting for a book and section, and recent runs. `GET /readings/books/{key}/outline` lists a book's sections.
  - `POST /readings` with `{book, where, doc_id?, again?}` cards a section in the background.
  - The api mounts the Helios volume `helios_cwa-library` (Calibre-Web-Automated's library) read-only at `/calibre`. A book goes in `config/books.yaml` with its Calibre id (the number in its folder name).
  - **Adding a book:**
    1. Put the PDF in Calibre, with Calibre-Web's upload, or by dropping it in `~/helios/stack/books/ingest` on the homelab, where Calibre-Web-Automated imports it.
    2. Add it to `config/books.yaml` with its Calibre id, a name, aliases for scan titles, and `course:` if it's the textbook for a current course.
    3. Check it. `books.outline` should list sections, and a printed page should land on the right PDF page. PDFs with page labels map by themselves, and for the rest, measure an `offset`. A PDF with no outline only takes pages.
       - Check that the bookmarks land on their headings (Griffiths QM's were a page early: `outline_shift`), and that sections have numbers (otherwise `number_sections`, or, when the bookmarks are missing or past fixing, an `outline:` file in `config/outlines/`, as for Strang, Axler and Demidovich). Also check that the PDF is only the book (University Physics had another book merged in after its index).
    4. Commit, and redeploy the api.
    5. Tag it in Calibre: `python3 scripts/calibre_tags.py` shows what would change, and `--apply` writes it.
- **Research papers:** the poller cards a Paperless document of type Paper that's tagged `mnemosyne`. `GET /papers` (propose token) lists recent ones with what they assume, and `POST /papers/{doc_id}?again=` (approve token) cards one now.
- **Books for the tutor** (propose token; the `mnemosyne-books` skill):
  - `GET /books` lists the books with their status, and `?book=<key>` gives one book's outline.
  - `GET /books/search?q=&book=` searches the full text. `GET /books/{key}/read?where=&images=auto|yes|no` returns a section's printed text with a citation, plus page images when the text can't carry the math. `GET /books/{key}/problems?where=&difficulty=` returns practice problems.
  - The full-text index is a cache in the `books_index` volume (`/cache/books.db`). The api warms it at startup and rebuilds a book's part when its PDF changes. It's safe to delete.
  - The MCP tools: `python3 ops/helios-hooks/patch_helios_books.py`, then rebuild mcp and mcp-local.
- **Questions:**
  - `GET /questions` lists them (approve token). `POST /questions` adds one from a session (the propose token is enough, and the MCP tool `mnemosyne_log_question` calls it).
  - `POST /questions/{id}/decision` takes `answered`, `dropped`, `reopen`, `card`, or `hyperion`.
  - `POST /questions/extract/{doc_id}` reads the handwritten questions from a filed lecture without carding it again (to catch up).
  - The api mounts the vault's `Sources/` at `/vault-sources`, and writes questions into the lecture stubs in `Sources/Paperless/` (`MNEMOSYNE_STUBS_DIR`). It reaches Hyperion through `http://mcp:8091/mcp`.
  - The MCP tool needs `python3 ops/helios-hooks/patch_helios_questions.py`, then a rebuild of mcp and mcp-local.
- **Metrics in Grafana:**
  1. Run `scripts/obelisk_secrets.sh` once more. It creates the `mnemosyne` bucket, and a token for that bucket only.
  2. Restart with `docker compose up -d api`.
  3. Import `ops/grafana/mnemosyne.json`, and choose the InfluxDB (Flux) data source.

  Until then, `secrets/influx_token` is an empty placeholder, and metrics are kept only in the Ledger.
- **The review page's endpoints** (approve token, unless it says otherwise):
  - `POST /reviews` sends a batch from a session. The propose token is enough, because nothing is approved when it's sent.
  - `GET /reviews` and `GET /reviews/{id}`. `DELETE /reviews/{id}` removes a review, but only while nothing in it is decided.
  - `POST /reviews/{id}/items`, `PUT …/notes`, and `POST …/finish` are the page's calls.
  - `GET /reviews/{id}/export` and `POST …/applied` are Claude's.
  - `POST /batches/{id}/cards` decides single cards on the Waiting tab.
  - `POST /drafts/{id}/revise` edits a card that's already approved or in Anki. It needs a reason, and the next write updates the note in place.
  - `POST /drafts/{id}/withdraw` takes back an approved card that never reached Anki.
  - `GET /review/decisions?since=` lists the decisions on each card, with notes and what the edits replaced.
- **The write job:** anki-core refuses a whole upsert when one new note's front duplicates a note that exists. The job then halves the chunk until that note fails alone, so the rest still land. That note stays approved with its error, and shows at the top of the Waiting tab.
- **iPad:** `POST /intake` with the propose token. See `docs/ipad-shortcut.md`.
- **The review page:** `http://$HELIOS_HOST_IP:8110/review`, from any device on the tailnet. The homelab's homepage has a tile for it. It has three tabs:
  - **From Claude:** batches Claude sent to `/reviews` in a session (the old claude.ai viewer). See the skill's `review.md`.
  - **Waiting:** every card from the pipeline still held in the Ledger, with approve, edit, or reject on each.
  - **Exams:** exam maps to confirm, and which lectures each upcoming exam covers (editable).
  - The page asks for the approve token once on each device, and keeps it in that browser. Aman copies the token from `secrets/approve_token` into Vaultwarden. Claude never handles it.
  - On an iPhone or iPad, use Share → Add to Home Screen.
  - Decisions made here and in Telegram both work. Whichever comes second is told "Already …".
  - Edits pass the same structural checks as proposals. What a card said before, and any note, are kept in `card_draft.before_json` and `decision_note`, for reviewing the canon.

- **Deploying a change:** `git pull && docker compose up -d --build api anki-core`. Since P4, anki-core runs with `MCP_SCOPES=read,write,admin`, and mnemosyne's client keeps a list of the tools it's allowed to call (`src/mnemosyne/anki/core_client.py`).
- **Health:** `curl http://$HELIOS_HOST_IP:8110/health`.
- **Logs:** `docker compose logs -f api anki-core`.
- **Pending batches:** `curl -H "Authorization: Bearer $(cat secrets/approve_token)" http://$HELIOS_HOST_IP:8110/batches?status=pending`.
- **Batches approved in the old viewer** (`drafts/*.json`): `docker compose exec api mnemosyne propose /app/drafts/<id>.json --origin viewer`. Copy the file in first, or pipe it in with `docker compose exec -T api mnemosyne propose /dev/stdin --origin viewer < drafts/<id>.json`.

## Unpack cards from metis

The `unpack` skill (part of the metis plugin since metis D-026) proposes its cards during the session when it can: with `scripts/propose_file.py` from Aman's
laptop, or with the MCP tool from a cloud session. A session that can only commit to metis leaves the payload in metis's
`cards/inbox/`, and the 04:15 job proposes it (`metis_inbox.py`). The cards are held for review, written only as Ledger drafts, and a
file that was already proposed changes nothing.

Do this once, **before** pulling the compose change that mounts it. A bind mount whose source is missing gets created empty and
owned by root, which then blocks the clone.

1. Clone metis next to amanim: `git clone git@github.com:almondshawarma/metis.git ~/helios/metis`. metis is
   private, so the homelab needs read access (a read-only deploy key on the repo, the same way as amanim if it has one).
2. Add `~/helios/metis` to `~/bin/nightly-git-pull.sh`, which already pulls amanim before 04:15.
3. `cd ~/helios/mnemosyne && git pull -q && docker compose up -d --build api`.
4. Check it: `docker compose exec -T api ls /metis/cards/inbox`. The next morning's log has a `metis_inbox` line with
   `files`, `created`, `skipped`, `rejected`, and `unreadable`.

### The laptop's propose token (for `scripts/propose_file.py`)

Aman does this once, in his own terminal, so Claude never sees the token:

1. Copy the propose token from the homelab straight into a file, without printing it. Do it in Git Bash (the script
   also reads the UTF-16 file PowerShell's `>` would write):
   `ssh obelisk 'cat ~/helios/mnemosyne/secrets/propose_token' > ~/.config/mnemosyne/propose_token`
2. On Windows, limit the file to your account:
   `icacls "$HOME\.config\mnemosyne\propose_token" /inheritance:r /grant:r "${env:USERNAME}:R"` (PowerShell).
   On Linux or macOS: `chmod 600 ~/.config/mnemosyne/propose_token`.
3. Try it on the tailnet. `python scripts/propose_file.py <payload.json>` prints the batch id, and anything invalid.
   It only ever proposes, so every card waits for review.

## Media (IPA audio, ASL videos)

- **IPA:** `python3 scripts/ipa_audio.py` (on the homelab, since it needs ffmpeg) fetches anything missing from `data/audio/ipa/` again. Commit the result.
- **Spoken language cards:** there's nothing to run. The api reads each M-Lang card's Target aloud with Piper when the card is
  first written (`speak/tts.py`). The voices are baked into the image from a pinned revision of `rhasspy/piper-voices`
  (in the Dockerfile), each language's voice is in `config/speech.yaml`, and rendered files are cached in `/cache/speech`
  (the `books_index` volume, which is safe to delete). A new language needs its voice in both places.
- **ASL:** `python3 scripts/asl_videos.py --first N`, run in `~/helios/mnemosyne`, fetches Signbank videos into `media/video/asl/`. That folder is gitignored and mounted read-only at `/media`. Create `media/` before the first `up`, or Docker makes it as root.
- **Cards:** `uv run scripts/ipa_cards.py` and `uv run scripts/asl_cards.py MANIFEST` build payloads for the review page. The writer attaches the media when it writes a card.

## Animations and lecture videos

Both run from a Claude Code session over ssh, and nothing is scheduled.
- **Animations:** `uv run scripts/render.py scenes/<course>/<name>.py [--final]` runs the pinned ManimCE image (pulled the
  first time it's used) in a sandbox. Finals land in `media/render/<slug>/`, which `/watch` serves.
  - **Clearing old videos:** each clip's video is deleted `keep_days` after it was last opened. The default is in
    `config/clips.yaml`, and the page sets it for each clip.
  - **The render runner** renders scenes from chats, and clips that were cleared. Run `mkdir -p media/render media/render-queue`
    once, then add a line to Aman's crontab (back it up first):
    ```
    * * * * * flock -n /tmp/mn-render.lock /usr/bin/python3 /home/you/helios/mnemosyne/scripts/render_runner.py >> /home/you/helios/mnemosyne/media/render-queue/runner.log 2>&1 # mnemosyne-render-runner
    ```
    Each render runs in its own container, from the pinned ManimCE image in `scripts/render.py`
    (`docs/security/clip-submit.md`).
  - **The MCP clip tools** need `python3 ops/helios-hooks/patch_helios_clips.py`, then a rebuild of mcp and mcp-local.
  - **The render image:** build it once, and again after any change to `services/manim/`:
    `docker build -t mnemosyne-manim:1 services/manim`.
  - **Aman's style layers:**
    - amanim is cloned at `~/helios/amanim`, and `~/bin/nightly-git-pull.sh` keeps it current. Renders and the api
      (`../amanim`, read-only) use it.
    - `scenes/brand.py` is his generated token file. Copy it in by hand (it's gitignored), or add mnemosyne to the
      `distribute:` list in `helios_tokens.yaml`.
  - **`mnemosyne_clip_toolkit`** needs `python3 ops/helios-hooks/patch_helios_toolkit.py`, then a rebuild of mcp and
    mcp-local.
- **Lecture videos:** the `watcher` service watches whatever the MCP tool `mnemosyne_video_request` queues.
  - Before its first `up`, create its folders as the host user: `mkdir -p media/watch media/watch-queue`.
  - Then run `docker compose up -d --build api watcher`. Rebuild the watcher after any change to `services/watch/`, for
    example bumping yt-dlp when YouTube breaks fetching.
  - Failures land in `media/watch-queue/<id>.failed`, and `docker compose logs watcher` shows them too.
  - From a session, `uv run scripts/watch.py <link>` runs the same image directly.
  - Each video's folder, `media/watch/<id>/`, takes about 16 MB for a lecture: the transcript, frames, and contact
    sheets. The video itself is never kept.
  - The MCP tools need `python3 ops/helios-hooks/patch_helios_videos.py`, then a rebuild of mcp and mcp-local.
- **Studies** (study mode, 2026-10-24): the same `watcher` takes `<id>@<start>-<end>.json` requests from
  `mnemosyne_video_study`, and writes `media/watch/<id>/study/<start>-<end>/`. That's about 1 MB per second of the span (40–60
  MB for a typical study, mostly the dense frames). Watching a video again keeps its studies.
  - The image has Debian's ffmpeg, which yt-dlp uses to fetch only the span. The image is about 830 MB.
  - From a session, `uv run scripts/watch.py <link> --study 1:20-1:50` runs here with the image's pinned packages, and
    `--on obelisk` runs it in the image.
  - The MCP tool needs `python3 ops/helios-hooks/patch_helios_video_study.py`, then a rebuild of mcp and mcp-local.

## If cards say "similarity check unavailable"

Dedupe couldn't reach Helios's Ollama, so it fell back to exact matching and held every card for review. Nothing is lost.
- **Check the container:** `docker ps -a | grep ollama`.
- **Check the GPU:** `nvidia-smi`. "Driver/library version mismatch" means an NVIDIA update replaced the libraries under a kernel module that's still running, and only a reboot fixes it. Reboot outside 04:00–04:45 Chicago time.
- **Ollama running on the CPU:** the homelab's `tools/ollama-gpu-guard.sh` (in cron, every 15 minutes) restarts it.
- **Checking held cards again:** once Ollama is back, held cards can be checked again by hand (`dedupe.classify` against `dedupe.index`), as on 2026-10-04 for Chen 1.4.

## If anki-core reports a full sync

A full sync is always Aman's decision, made on the desktop (invariant 3). anki-core stops writing and reports `FULL_SYNC required`. Resolve it on the laptop, then remove anki-core's copy so it downloads a fresh one:

```bash
docker compose stop anki-core
```

```bash
docker volume rm mnemosyne_anki_core_data
```

```bash
docker compose up -d anki-core
```

## Anki backups

`ops/anki-backup.sh` runs from Aman's crontab at 07:30 UTC, which is 02:30 in Chicago in summer and 01:30 in winter. That keeps it clear of the 04:00 rollover, mnemosyne's 04:15 job, and the Helios stack backup at 08:00 UTC.
- It stops only `helios-anki-sync`, for a few seconds, and archives `~/helios/stack/anki-sync/data`. That's the collection every device syncs to, plus its media.
- It checks the copy (`PRAGMA integrity_check`, plus the note, card, and review counts) before keeping it.
- Archives go to `/mnt/data/helios/backups/anki/`. `daily/` keeps the newest 30, and `monthly/` keeps the first archive of each month for 12 months.
- The log is `/mnt/data/helios/backups/anki/backup.log`.

The Helios stack bundle (`~/helios/helios-backup.sh`, with 7 kept) also contains this directory. These archives are the small, frequent copies of Anki alone.

**Restoring** (a human decision, like a full sync):
1. Pick the archive.
2. Stop the sync server: `cd ~/helios/stack && docker compose stop anki-sync`.
3. Move the current data aside: `mv anki-sync/data anki-sync/data.before-restore`.
4. Unpack the archive: `tar xzf /mnt/data/helios/backups/anki/daily/<archive>.tar.gz -C anki-sync`.
5. Start it again: `docker compose start anki-sync`.
6. Every device, and anki-core, now differs from the server. On the laptop, sync and choose **Download** from the server. Do the same on the phone and the iPad.
7. Reset anki-core as in the section above.
