"""The voices LTK can speak with, and which one it uses now.

A voice is an `Engine`: something that turns a text into sound. voice.py does the rest for all of them: reading maths, splitting
long lines, finding the words, pace, pauses, loudness, the cache. A new kind of voice is a subclass with `speak` and `read`, listed in `KINDS`.

Which one is used: `LTK_VOICE_NAME`, else `voice.use("...")` in the video file, else the choice saved by `ltk voices use`, else Phonon.
`voices.json` in `folder()` holds that choice and, for each voice that isn't built in, how to reach it and what its test measured.
"""
from __future__ import annotations

import contextlib
import difflib
import importlib
import json
import os
import sys
import threading

WINDOWS = sys.platform == "win32"
CACHE = os.path.expanduser(os.environ.get("LTK_CACHE", "~/.cache/ltk"))
SR = 24000


class NoVoice(RuntimeError):
    """The voice can't speak: the message says what to do."""


class BadSound(RuntimeError):
    """One take came back broken or silent: another try may be fine."""


class Engine:
    """One voice. `entry` is what is known about it: how to reach it, and what its test measured."""
    kind = ""
    paid = False            # costs money: LTK records only when asked, and says what it costs
    at_once = 1             # how many `speak` calls may run at the same time
    respell = False         # needs the respellings made for Phonon, like "oiler" for Euler
    limit, hard = 300, 400  # letters it gets at a time: about, and at most
    takes = 3               # tries for a line whose words don't come out right
    parts = ()              # the keys of `entry` that change the sound

    def __init__(self, name, entry):
        self.name, self.entry, self.stop = name, entry, threading.Event()    # stop: somebody else's request failed for good

    @classmethod
    def read(cls, name, **options):
        """(name, entry) if the user means a voice of this kind, else None."""

    def speak(self, text, take):
        """(sound, words): float32 samples at 24 kHz, and [(word, start, end)] in seconds, or None: then LTK finds them."""
        raise NotImplementedError

    def prepare(self):
        """Before its first test: check that it exists, and add to `entry` what `speak` needs."""

    def problem(self) -> str:
        """What the user has to do before it can speak, or ""."""
        return ""

    def identity(self) -> list:
        """What makes it sound different from another voice: part of every cache key."""
        return [self.kind, {k: self.entry[k] for k in self.parts if self.entry.get(k)}]

    def price(self, letters, seconds):
        """Dollars for that much narration, or None if it isn't known."""

    def close(self):
        """Give the memory back."""

    natural = property(lambda self: self.entry.get("natural", 1.0))   # how long its words last, against Phonon 13M's
    cost = property(lambda self: self.entry.get("cost", 0.5))         # seconds of work for a second of speech
    about = property(lambda self: self.name)


KINDS = {"phonon": "phonon.Phonon", "openrouter": "service.OpenRouter", "server": "service.Server", "python": "own.Python", "command": "own.Command"}


def _kind(kind):
    """The class; its file is imported only when a voice needs it."""
    file, name = KINDS[kind].split(".")
    return getattr(importlib.import_module("." + file, __name__), name)


# ---------------------------------------------------------------- what the user chose

def folder() -> str:
    """Where LTK keeps the user's choices."""
    if WINDOWS:
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "ltk")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "ltk")


def _json(name) -> dict:
    path = os.path.join(folder(), name)
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        pass
    raise NoVoice(f"{path} can't be read. Repair it, or delete it and choose again: ltk voices")


def _write(name, data):
    """Whole or not at all, and for the user's eyes only from its first byte (on Windows the folder itself is private)."""
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    path = os.path.join(folder(), name)
    tmp = f"{path}.{os.getpid()}.tmp"
    with contextlib.suppress(OSError):
        os.remove(tmp)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def saved() -> dict:
    """{name: entry} of the voices that have been set up."""
    d = _json("voices.json").get("voices") or {}
    return {k: e for k, e in d.items() if isinstance(e, dict)}


def save(name="", entry=None, use=False):
    """Remember a voice. `use`: speak with it from now on; with no name, with the built-in one again."""
    global _now
    d = _json("voices.json")
    if entry is not None:
        d.setdefault("voices", {})[name] = entry
    if use:
        d["use"] = name
    _write("voices.json", d)
    _now = None     # the file's time alone won't show it: on Windows two of them within 16 ms get the same


def key(place) -> str:
    """The user's key for a service ("openrouter", or a server's address), or ""."""
    return (place == "openrouter" and os.environ.get("OPENROUTER_API_KEY") or _json("keys.json").get(place) or "").strip()


def save_key(place, value):
    _write("keys.json", {**{k: v for k, v in _json("keys.json").items() if k != place}, **({place: value} if value else {})})


# ---------------------------------------------------------------- which voice

_video = ""      # what the video file asks for
_open = {}       # {(name, entry as text): engine}, so that a model stays loaded
_now = None      # ((name, time of the file of choices), engine): the last answer of get()


def use(name=""):
    """In a video file, before the scenes: speak this one with another voice. `ltk voices` lists the names."""
    global _video
    _video = name or ""


def find(name, **options):
    """(name, entry) of a voice, from its name, address or file."""
    mine = saved()
    if not options and name in mine:
        return name, mine[name]
    for kind in KINDS:
        got = _kind(kind).read(name, **options)
        if got:
            return got[0], {"kind": kind, **got[1]}
    from .phonon import NAMES
    near = difflib.get_close_matches(name.lower(), [n.lower() for n in [*mine, *NAMES]], 3, 0.6)
    near = [n for n in [*mine, *NAMES] if n.lower() in near]
    raise NoVoice(f"There's no voice {name!r} on this computer." + (f" Did you mean {' or '.join(near)}?" if near else "") + " See them all: ltk voices")


def make(name, entry) -> Engine:
    if entry.get("kind") not in KINDS:
        raise NoVoice(f"The voice {name!r} in {os.path.join(folder(), 'voices.json')} is of no kind that LTK knows. Set it up again: ltk voices")
    at = name, json.dumps(entry, sort_keys=True)
    if at not in _open:
        _open[at] = _kind(entry["kind"])(name, entry)
    return _open[at]


def get(name="") -> Engine:
    """The voice of that name, or without one the voice in use."""
    global _now
    if isinstance(name, Engine):
        return name
    name = name or os.environ.get("LTK_VOICE_NAME") or _video
    try:
        at = name, os.stat(os.path.join(folder(), "voices.json")).st_mtime_ns
    except OSError:
        at = name, 0
    if _now is None or _now[0] != at:
        _now = at, make(*find(name or _json("voices.json").get("use") or _kind("phonon").standard()))
    return _now[1]


def close():
    """Give the memory of every loaded voice back."""
    for v in _open.values():
        v.close()


# ---------------------------------------------------------------- sound, as the engines get it

def sound(source, rate=0, channels=1):
    """float32 mono samples at 24 kHz from a sound file (a path or its bytes), or from raw 16-bit samples at `rate`."""
    import io

    import av
    import numpy as np
    out, to = [], av.AudioResampler(format="flt", layout="mono", rate=SR)
    try:
        if rate:
            raw = np.frombuffer(source[:len(source) // (2 * channels) * 2 * channels], "<i2").reshape(-1, channels).astype(np.float32).mean(1)
            frame = av.AudioFrame.from_ndarray((raw / 32768)[None].astype(np.float32), format="flt", layout="mono")
            frame.sample_rate = rate
            out = [f.to_ndarray().reshape(-1) for f in [*to.resample(frame), *to.resample(None)]]
        else:
            with av.open(io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else os.fspath(source)) as f:
                for frame in f.decode(audio=0):
                    out += [g.to_ndarray().reshape(-1) for g in to.resample(frame)]
            out += [g.to_ndarray().reshape(-1) for g in to.resample(None)]
    except FileNotFoundError:
        raise
    except (av.error.FFmpegError, ValueError, IndexError) as e:
        raise BadSound(f"that isn't a sound file ({type(e).__name__})") from None
    wav = np.concatenate(out).copy() if out else np.zeros(0, np.float32)
    if len(wav) < SR // 20 or not np.isfinite(wav).all() or np.abs(wav).max() < 1e-3:
        raise BadSound(f"{len(wav) / SR:.1f} s of silence" if len(wav) and np.isfinite(wav).all() else "no sound")
    return wav
