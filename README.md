# mnemosyne

> (NOTE: This cut is almost entirely AI-maintained and updated, automatically taking cuts from what I actually work on)

**Claude turns what I'm studying into flashcards, and [Anki](https://apps.ankiweb.net) brings each one back about when I'd start to forget it.**

I love working things out from first principles, but it's slow going when I have to stop and look up every little piece. So the cards hold the pieces. I review a lot of them on walks, where Anki reads them out loud, formulas included, and I answer on a tiny game controller!

![Two flashcards on a web page, one about fission and one about fusion. A cursor approves each one.](docs/public/review.gif)

*Two cards from Claude, waiting for me to check them.*

## Try it

I built this around my own classes, so let your Claude rebuild it around yours. Open [Claude Code](https://claude.com/claude-code) and paste this:

```
Clone https://github.com/almondshawarma/mnemosyne-public, read SETUP.md, and help me set it up. Ask me what I need first.
```

You only need Anki to start, and it'll have you back up your cards before anything changes.

## How it works

Say I'm reading about fission.

1. Claude finds something worth remembering and makes it a question: *About how much energy does one U-235 fission release?* It follows [these rules](.claude/skills/mnemosyne-cards/SKILL.md) for a good card.
2. I approve the card, fix it, or throw it out.
3. Anki asks me. Each time I get it right, it waits longer before asking again.

## Your own Anki server

Anki syncs your devices through AnkiWeb, which is free and works fine here. You can also run the sync server yourself, since it comes with Anki. Then approved cards go straight into your collection, but backups are up to you. Ask Claude for [part B](SETUP.md#3-b-their-own-server), or follow [Anki's guide](https://docs.ankiweb.net/sync-server.html).

## What isn't working yet

- **The automatic parts,** like a lecture becoming cards by itself, only run on [Helios](https://github.com/almondshawarma/homelab), my home server.
- **Nobody else has set this up yet,** as far as I know. If you get stuck, please [tell me](https://github.com/almondshawarma/mnemosyne-public/issues).
- **Some links go nowhere,** because my class material isn't in this copy.

## Where to go next

| If you want to | Start with |
|---|---|
| Set it up | [SETUP.md](SETUP.md) |
| See the whole design | [The plan](PLAN.md) |
| Animate what you learn | [amanim](https://github.com/almondshawarma/amanim) |

## Thanks

To everyone who makes [Anki](https://apps.ankiweb.net), which is free and open source. Buying the iPhone app helps fund it. Cards reach the server through raslab's [anki-sync-mcp](https://github.com/raslab/anki-sync-mcp). This project isn't affiliated with either.

## License

The code is [MIT](LICENSE). The fonts, the IPA recordings, and `services/anki-core` keep their own licenses, which sit beside them.
