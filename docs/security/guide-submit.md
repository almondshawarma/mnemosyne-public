# Security review: chats propose guides to file (2026-11-20)

## What changed

A claude.ai session wrote the guide "Why Light Moves at c" but couldn't file it: no Helios tool uploads to Paperless
or builds decks, and the cloud sandbox can't reach the tailnet. Aman asked for tools so a chat can do it next time.
The handoff asked for tools that file and tag directly. Aman chose (2026-11-20) to keep invariant 7 instead: **the
chat proposes, and he files with one tap on /review.**

**What it adds:**
- `mnemosyne_guide_submit`, `mnemosyne_guides`, and `mnemosyne_topics`, on every MCP instance, including the
  cloud-facing one (`ops/helios-hooks/patch_helios_guide_submit.py`). `mnemosyne_search_cards` now returns tags.
- `POST /guides/proposals`, `GET /guides/{slug}/status`, and `GET /topics`, which take the propose token.
- `GET /guides/proposals`, `GET /guides/proposals/{id}/pdf`, and `POST /guides/proposals/{id}/decision`, which take
  the approve token (the review page).
- The api reads `/vault-sources/.inbox`, the vault's `Sources/.inbox` (`MNEMOSYNE_GUIDE_INBOX`).

**How a guide travels:**
1. The chat writes the PDF into the laptop's `C:\Helios\Sources\.inbox` through the desktop app's connected folder
   (`device_commit_files`). Syncthing's `helios-sources` folder carries it to `/mnt/data/helios/vault/Sources/.inbox`
   on the Obelisk. Obsidian hides dot-folders, so it never shows up in the vault.
2. The chat calls `mnemosyne_guide_submit` with the manifest and the file's **name**. The api checks both and stores
   the proposal in the Ledger (`guide_proposal`), with the PDF's sha256.
3. Aman opens /review, reads the PDF and the sections, and taps File or Reject. File runs the same code as
   `scripts/guide.py publish` (`publish_guide`). It files the PDF in Paperless, builds the section decks under
   invariant 9's standing exception for guides, and links the guide's waiting cards. Then it moves the PDF to
   `.inbox/filed/`.

## Threats and what stops them

| Threat | Control |
|---|---|
| A cloud chat (or someone with the propose token) files a document or changes decks | The propose token only stores a proposal. Filing and deck builds run only from `POST /guides/proposals/{id}/decision`, which takes the approve token (the review page, Telegram, local tools). Invariant 7 holds. |
| The tool reads files elsewhere on the Obelisk | The tool sends a file *name*, never a path or bytes. The api takes only a plain name ending `.pdf`: no `/`, no `..`, not in `filed/`. It refuses symlinks and checks that the resolved parent is the inbox itself. |
| The PDF is swapped after Aman looked at it | The sha256 is pinned at proposal. Filing re-reads the file and refuses it if the hash changed ("propose it again"). |
| A non-PDF or huge file is filed | It must start with `%PDF` and be at most 60 MB. Paperless consumes it as a document. It is never executed, and its text is only OCR'd and indexed, as with any upload. |
| The manifest injects into deck names, tags, or the page | `guides.from_manifest` checks it, as for `scripts/guide.py`: slug `^[a-z0-9]+(-[a-z0-9]+)*$`, deck `^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$`, section names without `:`, `"`, or `\`. Every section note id must exist in Anki (a read through anki-core). Paperless tags must already exist: an unknown one is skipped and logged, never created. The review page HTML-escapes every field. |
| Flooding the queue | At most 10 guides wait at once. The same slug proposed again replaces its waiting proposal. A note is capped at 2,000 characters. |
| Cards change without review | Not through this tool. Cards still go through `mnemosyne_propose_cards` and wait on /review. Filing only fills `SourceLink` on drafts still pending that carry the guide's `src::guide::<slug>::` tag and an empty or `{doc}` link, pointing it at the filed guide. |
| Reading the vocabulary or tags leaks something | `GET /topics` is `config/topics.yaml`, which is committed to the public repo cut too. Tags come back only on cards the propose token can already search. |

## What it doesn't touch

- Notes in Anki: no field, tag, or schema change (invariants 1–5). A section's existing cards are named by id in the
  manifest, so the guide's filtered decks find them without retagging.
- The TAMU gateway: nothing is spent.
- The PDF never travels through a tool argument, so a 25-page guide doesn't cost the chat hundreds of thousands of
  tokens.
