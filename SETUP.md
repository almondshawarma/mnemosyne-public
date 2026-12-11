# Setting up mnemosyne

This page is for Claude. Someone has asked you to set mnemosyne up for them, and you're in a clone of this repo. Read
it all first, then go one step at a time, saying what each step does and checking that it worked.

mnemosyne was built by one person, Aman, for himself. Where a doc or a skill here says "Aman", read it as the person
you're helping. `CLAUDE.md` and `docs/deploy.md` describe his own server: don't follow them for this.

## Rules

1. **Back up first.** Before anything touches their Anki, they export everything: Anki → File → Export → Anki
   Collection Package (`.colpkg`), with media. Wait until they say the file exists.
2. **They answer every Upload or Download question.** When Anki asks, the wrong choice erases one side. Tell them which
   one to press and why, and let them press it.
3. **Passwords and tokens stay out of the chat.** You make them as files. They open the file themselves. Never print one.
4. **Nothing faces the open internet.** No port forwarding and no public tunnel. The server has no encryption.
5. **Only Anki opens their collection file.** Never open `collection.anki2` yourself.
6. Say so when something fails or can't work for them. Don't work around it quietly.

The commands below are for a Unix shell. On Windows, use Git Bash.

## 1. Ask

- What are you studying?
- Is Anki on this computer, which version, and do you already have cards?
- Is there a computer that stays on, with Docker? (Optional.)
- Do you review on a phone?

Then help them pick:

| | They need | They get |
|---|---|---|
| **A. Just the cards** | Anki 26 or newer, [uv](https://docs.astral.sh/uv/) | You write cards by the rules here, and they import a file |
| **B. Their own server** | A, plus Docker on a computer that stays on | Their own sync server, and a page where they approve cards that then appear in Anki |

When in doubt, start with A. Everything in A is needed for B.

## 2. A: just the cards

1. **Back up** (rule 1).
2. **Add the note types and decks.** Read `scripts/anki_apply.py` (`notetypes`) so you can say what it does: it adds
   note types named `M-…` and changes nothing that exists. They paste this into Anki's debug console
   (Ctrl+Shift+; in Anki's main window, or Cmd+Shift+; on a Mac) and press Ctrl+Enter, or Cmd+Enter. Fill in the path.

   ```python
   import runpy
   m = runpy.run_path(r"PATH-TO-THIS-REPO/scripts/anki_apply.py")
   print(m["notetypes"](mw.col, dry_run=False))
   for name in ("Now", "Core", "Reservoir"):
       mw.col.decks.id(name)
   mw.reset()
   ```

   `Now` is for what they're learning this term, `Core` for what they want to keep, and `Reservoir` for what can wait.
3. **Make it theirs.** Change these files, show them the changes, and keep the formats:
   - `config/topics.yaml`: the subjects. A card's `topic::` tags have to come from here. It leans toward physics, math,
     and nuclear engineering, so add theirs.
   - `config/decks.yaml`: the decks, if they want others. Every deck here has to exist in Anki.
   - `.claude/skills/mnemosyne-cards/SKILL.md`: the first paragraph says who the cards are for. Rewrite it for them.
     Leave the numbered rules alone until they've reviewed some cards.
4. **Write a few cards.** Follow that SKILL.md on something they give you, and save the JSON as `first-cards.json`.
   Five cards is plenty. Then:

   ```bash
   uv run scripts/cards_to_anki.py first-cards.json
   ```

   It checks every card and writes a file per note type in `cards/`. They import each with File → Import. The same file
   imported twice adds nothing.
5. **Check:** in Anki's browser, `tag:gen::ai` finds the cards, and the math displays.

## 3. B: their own server

Three containers (`compose.solo.yaml`): `anki-sync`, which is Anki's own sync server; `anki-core`, an Anki client that
adds the approved cards; and `api`, the review page. Do all of A first.

1. **Settings and secrets.** In this folder, on the computer that stays on:

   ```bash
   mkdir -p secrets && chmod 700 secrets
   for s in anki_sync_password anki_core_token propose_token approve_token; do
     [ -s secrets/$s ] || python3 -c 'import secrets; print(secrets.token_urlsafe(24), end="")' > secrets/$s
   done
   chmod 644 secrets/*
   ```

   Then write `.env` with three lines: `ANKI_SYNC_USERNAME` (any name), `TZ` (theirs, like `America/New_York`), and
   `BIND_IP`. Leave `BIND_IP` at `127.0.0.1` if Anki is on this same computer and there's no phone. Otherwise put
   [Tailscale](https://tailscale.com) on each device and use this computer's Tailscale address (`tailscale ip -4`).
2. **Start the sync server.**

   ```bash
   docker compose -f compose.solo.yaml up -d --build anki-sync
   ```

3. **Point Anki at it.** They go to Anki → Preferences → Syncing, log out of AnkiWeb if they're logged in, set the
   self-hosted sync server to `http://BIND_IP:27701/`, and restart Anki. Then they press Sync and log in with
   the username from `.env` and the password in `secrets/anki_sync_password`. Anki asks whether to upload or download:
   **Upload**, because the server is empty. (Anki says "AnkiWeb" even when it means their server.) Wait for this to
   finish before the next step.
4. **Start the rest.** The setting in front is for this first start only:

   ```bash
   ANKI_BOOTSTRAP_MODE=download_if_empty docker compose -f compose.solo.yaml up -d --build --wait anki-core
   docker compose -f compose.solo.yaml up -d --build --wait
   curl -s http://BIND_IP:8110/health
   ```

   `anki-core` refuses to start if the server is empty, or if it would have to upload. If it keeps restarting, read
   `docker compose -f compose.solo.yaml logs anki-core`.
5. **Send some cards to the review page.** You may use the propose token from its file. It can't approve anything.

   ```bash
   uv run .claude/skills/mnemosyne-cards/review.py hold cards.json --id first-batch --title "First cards" --kind cards body.json
   curl -s -X POST -H "Authorization: Bearer $(cat secrets/propose_token)" -H "Content-Type: application/json" \
     --data-binary @body.json http://BIND_IP:8110/reviews
   ```

   Use cards they didn't import in A. Anki refuses two with the same front.
6. **They approve.** They open `http://BIND_IP:8110/review`, paste the token from `secrets/approve_token` (once per
   device), and approve a card. Then they press Sync in Anki.
7. **Check:** the card is in Anki. If it isn't, the page's Waiting tab says why.
8. **The phone.** In the app's sync settings, set the custom sync server to `http://BIND_IP:27701/`, log in the same
   way, and choose **Download**.

From then on, "make cards from this" is steps 5 and 6. Before writing cards, search what they have:
`curl -s -H "Authorization: Bearer $(cat secrets/propose_token)" "http://BIND_IP:8110/learner/search?q=entropy"`.
After a change in `config/` or `SKILL.md`, rebuild: `docker compose -f compose.solo.yaml up -d --build api`.

## Only the Anki server

For someone who only wants to host their own sync: rule 1, then B's steps 1 to 3 and 8. Anki's
[own guide](https://docs.ankiweb.net/sync-server.html) covers running it without Docker, HTTPS, and several users.

- **Update the server before the apps.** Newer apps can stop syncing with an older server. Raise `ANKI_VERSION` in
  `services/anki-sync/Dockerfile`, then rebuild.
- **Backups are theirs now.** AnkiWeb no longer holds a copy. Anki's automatic backups help if that computer survives,
  so export a `.colpkg` somewhere else now and then.
- **To go back to AnkiWeb:** clear the server address in Preferences, log in to AnkiWeb, and choose Upload.

## What doesn't work here

These need [Helios](https://github.com/almondshawarma/homelab), Aman's home server:

| Part | Needs |
|---|---|
| Lectures becoming cards as they're filed | Paperless and an LLM gateway |
| Checking numbers and near-duplicates by itself | the same, plus Ollama. Here you check both yourself, as SKILL.md says |
| Exam decks, walk decks, daily limits | `anki-core` with admin rights, and decks set up like his. Left off so their schedule isn't touched |
| The `mnemosyne_*` tools, and every skill but `mnemosyne-cards` | Helios's MCP server |
| Telegram, Grafana, books, videos, clips | Their own services |

If they want one of these, `docs/deploy.md` and `PLAN.md` show how his works. Treat it as a project of its own, and tell
them what it takes before starting.
