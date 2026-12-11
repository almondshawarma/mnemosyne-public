"""Pre-rendered speech for language cards (PLAN §P5): a local neural voice (Piper) on the api's CPU, free and offline.

An M-Lang card's TargetAudio is its Target read aloud by its Lang's voice (config/speech.yaml). A file's name comes
from the voice, its pace, and the text, so a sentence is rendered and stored once, and a re-run changes nothing.
Rendered files stay in a cache folder, which is also what the review page plays before a card is approved.
"""

import hashlib
import html
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast

import structlog
import yaml

if TYPE_CHECKING:
    from piper import PiperVoice

log = structlog.get_logger()

LEAD_IN_S = 0.25        # silence before the voice: Bluetooth earbuds wake up on the first sound and clip it
VOLUME = 0.8            # Piper normalizes to full scale; a little under it keeps the mp3 from clipping
MP3_KBPS = 64


@dataclass(frozen=True)
class Voice:
    lang: str           # the card's Lang, e.g. "fr-FR"
    model: str          # a Piper voice, e.g. "fr_FR-siwis-medium" (the .onnx and .onnx.json in the voices folder)
    length_scale: float = 1.0


Render = Callable[[Voice, str], bytes]


def spoken(field: str) -> str:
    """What gets read aloud: the field without markup, entities, or runs of whitespace."""
    text = re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>|</(?:div|p|li)>", " ", field, flags=re.IGNORECASE))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def filename(voice: Voice, text: str) -> str:
    digest = hashlib.sha256(f"{voice.model}|{voice.length_scale}|{text}".encode()).hexdigest()[:16]
    return f"mn_tts_{voice.lang.split('-')[0].lower()}_{digest}.mp3"


def readable(path: Path) -> bool:
    """A voice file the api can open. Speech is optional: a file it can't read is a missing voice, never a crash."""
    try:
        with path.open("rb"):
            return True
    except OSError:
        return False


def load_voices(config_dir: Path) -> dict[str, Voice]:
    path = config_dir / "speech.yaml"
    if not path.exists():
        return {}
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    langs: dict[str, dict[str, Any]] = raw.get("languages") or {}
    return {lang: Voice(lang, str(v["voice"]), float(v.get("length_scale", 1.0))) for lang, v in langs.items()}


class Speech:
    """The voices, and where rendered files are kept. `render` is Piper unless a test passes its own."""

    def __init__(self, voices: dict[str, Voice], cache_dir: Path, render: Render) -> None:
        self.voices = voices
        self.cache_dir = cache_dir
        self.render = render

    @classmethod
    def load(cls, config_dir: Path, voices_dir: Path | None, cache_dir: Path | None) -> "Speech | None":
        """None when there's nowhere to keep files or no voice file is installed: cards are written without audio."""
        voices = load_voices(config_dir)
        if voices_dir is None or cache_dir is None:
            return None
        present = {k: v for k, v in voices.items() if readable(voices_dir / f"{v.model}.onnx")}
        if missing := sorted(set(voices) - set(present)):
            log.warning("speech_voice_missing", langs=missing, voices_dir=str(voices_dir))
        if not present:
            return None
        return cls(present, cache_dir, lambda voice, text: piper_mp3(voices_dir, voice, text))

    def path(self, lang: str, field: str) -> Path | None:
        """The rendered file for this text in this language, rendering it if it isn't cached yet. None when the
        language has no voice or there's nothing to say."""
        voice, text = self.voices.get(lang.strip()), spoken(field)
        if voice is None or not text:
            return None
        dest = self.cache_dir / filename(voice, text)
        if not dest.exists():
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            data = self.render(voice, text)
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(dest)               # a reader never sees half a file
            log.info("speech_rendered", lang=voice.lang, file=dest.name, chars=len(text), bytes=len(data))
        return dest


class _Encoder(Protocol):
    """lameenc.Encoder, which ships without types."""

    def set_bit_rate(self, kbps: int) -> None: ...
    def set_in_sample_rate(self, hz: int) -> None: ...
    def set_channels(self, n: int) -> None: ...
    def set_quality(self, q: int) -> None: ...
    def encode(self, pcm: bytes) -> bytes: ...
    def flush(self) -> bytes: ...


@cache
def _piper(model: Path) -> "PiperVoice":
    from piper import PiperVoice  # imported here: the api starts, and tests run, without loading it

    return PiperVoice.load(model)


def piper_mp3(voices_dir: Path, voice: Voice, text: str) -> bytes:
    import lameenc
    from piper import SynthesisConfig

    pv = _piper(voices_dir / f"{voice.model}.onnx")
    rate = int(pv.config.sample_rate)
    pcm = b"".join(chunk.audio_int16_bytes for chunk in pv.synthesize(
        text, SynthesisConfig(length_scale=voice.length_scale, volume=VOLUME)))
    enc = cast(_Encoder, lameenc.Encoder())  # pyright: ignore[reportUnknownMemberType]
    enc.set_bit_rate(MP3_KBPS)
    enc.set_in_sample_rate(rate)
    enc.set_channels(1)
    enc.set_quality(2)
    lead_in = b"\x00\x00" * int(rate * LEAD_IN_S)
    return bytes(enc.encode(lead_in + pcm)) + bytes(enc.flush())
