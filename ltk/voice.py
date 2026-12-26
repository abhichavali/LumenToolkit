"""Narration for LTK: a text becomes a clip of speech with the time of every word. Which voice speaks is chosen in `ltk/voices/`.

    from ltk import voice
    clip = voice.synth("Now flip the list. [pause 0.8] Every pair swaps.")
    clip.path, clip.dur                      # 24 kHz mono 16-bit wav, seconds
    [(w.text, w.start) for w in clip.words]  # w.i0:w.i1 is the span in the text you passed

    voice.use("Hugh")         # in a video file, before the scenes: this video's voice (`ltk voices` lists them)
    voice.estimate(text)      # same words, estimated times: no model, no audio, instant
    voice.cached(text)        # the clip if it is already on disk, else None
    voice.synth_many(texts)   # a batch: loads the model once, skips what is cached
    voice.bill(texts)         # what recording them would send to a service, and cost
    voice.ready()             # can it record now, without a download or a key?
    voice.unload()            # give the memory back

In the text:
    [pause 0.8]               0.8 s of extra silence, never spoken, never in `words`
    [Cooley](Kooley)          say it as if spelled this way (voices take no phonemes)
    blank line                a paragraph pause
    2x, O(N log N), N/2, x^2, 10,000, pi and other Greek letters, =, +, <=   read as maths
`LEXICON` maps a word to a respelling, for every voice; add to it freely.

`words` holds every spoken word in order. Punctuation, brackets and hyphens split words
("divide-and-conquer" is three, "O(N log N)" is O, N, log, N; "2x", "10,000" and "don't" are one).

Most voices give sound only: `ltk/align.py` finds the words in it. Importing this module is cheap; the engine loads on the first cache miss.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sys
import threading
import unicodedata
import warnings
from dataclasses import asdict, dataclass

from ltk import voices
from ltk.voices import SR, BadSound, NoVoice, use  # noqa: F401

VERSION = 11  # bump when the sound or the timing changes: it is part of every cache key
HOME = voices.CACHE
CACHE_DIR = os.path.join(HOME, "voice")

# Pacing. Silence (seconds) that a mark gets at least; the model's own pause counts towards it.
PAUSE = {",": 0.22, ";": 0.40, ":": 0.40, "—": 0.38, "…": 0.65, ".": 0.62, "!": 0.62, "?": 0.70, "¶": 1.0,
         "(": 0.20, ")": 0.20}
RATE = 0.92           # tempo that `speed=1.0` stands for, against Phonon 13M: about 160 words a minute with the pauses
STRETCH = 0.8, 1.3    # how far another voice is slowed down or sped up to come out at the same pace
PAD_HEAD, PAD_TAIL = 0.06, 0.16   # silence kept around the speech of a clip
LAG = 0.008           # the aligner is this late, against word starts read off spectrograms
LOUDNESS, PEAK = -20.0, 0.89  # gated RMS in dBFS; sample peak

# word -> a respelling. Plurals, possessives and capitals follow from the entry.
# Add your own: voice.LEXICON["Kuratowski"] = "Kura-toff-ski"
LEXICON: dict[str, str] = {
    "NumPy": "num-pie", "SciPy": "sigh-pie", "LaTeX": "lay-tech", "ReLU": "ray-loo", "JSON": "jason", "sinh": "cinch", "tanh": "tanch",
    "iff": "if and only if", "lim": "limit", "cos": "cosine", "ln": "natural log", "det": "determinant",
    "km": "kilometers", "cm": "centimeters", "kg": "kilograms",
}
# What only Phonon misreads. Other voices get the word itself; the aligner gets this, since it says how the word sounds.
_PHONON = {
    "RSA": "are-ess-ay",
    "Euler": "oiler", "Fourier": "four-yay", "Laplace": "la-plahss", "Cauchy": "koh-shee", "Gauss": "gouse",
    "Markov": "mark-off", "Poisson": "pwa-sone", "Lagrange": "la-grahnj", "Navier": "navvy-ay", "Nyquist": "nigh-quist",
    "Galois": "gal-wah", "Noether": "nur-ter", "Descartes": "day-cart", "Leibniz": "libe-nits", "Poincare": "pwahn-car-ay",
    "Erdos": "air-dish", "Ito": "ee-toe", "Lyapunov": "lee-ahpoo-noff", "Turing": "touring", "Feynman": "fine-man",
    "Archimedes": "arka-mee-deez", "Fibonacci": "fibbo-notchy", "Thames": "tems",
    "psi": "sigh", "xi": "zigh", "chi": "kye", "zeta": "zay-ta",
    "parabola": "puh-rabble-uh", "hyperbola": "high-purrbola", "asymptote": "assim-tote", "axes": "ax-eez",
    "vertices": "verta-seez", "indices": "inda-seez", "isosceles": "eye-sossa-leez",
}


@dataclass
class Word:
    text: str
    start: float  # seconds in the clip
    end: float
    i0: int       # character span in the original text
    i1: int


@dataclass
class Clip:
    text: str
    path: str | None
    dur: float
    words: list[Word]
    draft: bool


# ---------------------------------------------------------------- text -> tokens

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_BIG = ["", "thousand", "million", "billion", "trillion", "quadrillion"]
_ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
        "twelve": "twelfth"}
_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ϵ": "epsilon", "ζ": "zeta",
          "η": "eta", "θ": "theta", "ι": "iota", "κ": "kappa", "λ": "lambda", "μ": "mu", "µ": "mu", "ν": "nu",
          "ξ": "xi", "π": "pi", "ρ": "rho", "σ": "sigma", "ς": "sigma", "τ": "tau", "υ": "upsilon", "φ": "phi",
          "ϕ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega", "Γ": "gamma", "Δ": "delta", "Θ": "theta",
          "Λ": "lambda", "Ξ": "xi", "Π": "pi", "Σ": "sigma", "Φ": "phi", "Ψ": "psi", "Ω": "omega"}
_ABBR = {"dr.": "doctor", "mr.": "mister", "mrs.": "missus", "ms.": "miz", "vs.": "versus", "etc.": "et cetera",
         "e.g.": "for example", "i.e.": "that is"}
_SYMBOL = {"<=": "is at most", ">=": "is at least", "!=": "is not equal to", "->": "goes to", "=>": "implies",
           "==": "equals", "=": "equals", "+": "plus", "−": "minus", "×": "times", "·": "times", "⋅": "times", "*": "times",
           "÷": "divided by", "±": "plus or minus", "≠": "is not equal to", "≈": "is approximately",
           "≤": "is at most", "≥": "is at least", "<": "is less than", ">": "is greater than", "%": "percent",
           "&": "and", "@": "at", "∞": "infinity", "√": "the square root of", "∑": "the sum of",
           "∏": "the product of", "∫": "the integral of", "∂": "partial", "∇": "del", "→": "goes to",
           "⇒": "implies", "∈": "in", "°": "degrees", "∘": "of", "#": "number", "~": "about",
           "²": "squared", "³": "cubed", "∝": "is proportional to", "∩": "intersect", "∪": "union", "∀": "for all",
           "∃": "there exists", "′": "prime", "½": "one half", "¼": "one quarter", "¾": "three quarters",
           "ℝ": "R", "ℂ": "C", "ℤ": "Z", "ℕ": "N", "$": "dollars", "£": "pounds", "€": "euros"}
_SUBS = {c: str(i) for i, c in enumerate("₀₁₂₃₄₅₆₇₈₉")} | {"ₙ": "n"}
_SUPS = {c: str(i) for i, c in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹") if c not in "²³"} | {"ⁿ": "n", "ⁱ": "i", "⁻": "minus"}
_PUNCT = {",": ",", ";": ";", ":": ":", ".": ".", "!": "!", "?": "?", "…": "…", "—": "—", "–": "—", "―": "—",
          "(": "(", ")": ")", "[": "(", "]": ")", "“": "“", "”": "”", "«": "“", "»": "”", "{": "", "}": "",
          "|": "", "_": "", "`": "", "\\": "", "‘": "", "’": "", "'": "", "-": "", "−": "", "‐": "", "‑": "", "•": "",
          "/": "", "^": ""}
_FUNCS = {"sin": "sine", "cos": "cosine", "tan": "tangent", "ln": "natural log", "exp": "exp", "log": "log",
          "lg": "log", "det": "determinant", "arcsin": "arc sine", "arccos": "arc cosine", "arctan": "arc tangent"}

_MARK = re.compile(r"\[pause\s+(\d*\.?\d+)\s*s?\]|\[([^\[\]]+)\]\(([^()\s][^()]*)\)", re.I)


def shown(text, a=0, b=None):
    """text[a:b] as the viewer reads it: without [pause 1], and [Cooley](Kooley) as Cooley."""
    keep = bytearray(b"\1" * len(text))
    for m in _MARK.finditer(text):
        x, y = m.span(2) if m.group(2) else (m.end(), m.end())
        keep[m.start():x], keep[y:m.end()] = bytes(x - m.start()), bytes(m.end() - y)
    return re.sub(r"  +", " ", "".join(c for c, k in zip(text[a:b], keep[a:b]) if k))

_L = r"[^\W\d_²³¹⁰-₟½¼¾]"  # a letter
_LEX = re.compile(r"""
    (?P<para>\n[ \t]*\n\s*)
  | (?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d*\.\d+|\d+)(?P<ord>(?:st|nd|rd|th)(?!LETTER))?
  | (?P<abbr>(?:LETTER\.){2,}|(?:Dr|Mr|Mrs|Ms|vs|etc)\.)
  | (?P<word>LETTER(?:LETTER|[\u0300-\u036f]|['’](?=LETTER))*)
  | (?P<dots>\.{2,}) | (?P<dash>-{2,}|(?<=\s)-(?=\s)) | (?P<le><=|>=|!=|->|=>|==)
  | (?P<ws>\s+) | (?P<sym>.)
""".replace("LETTER", _L), re.X | re.S)


@dataclass
class _Tok:
    """One spoken word (`say`), or a mark (`punct`), or an explicit pause (`gap`)."""
    i0: int
    i1: int
    say: str = ""
    punct: str = ""
    gap: float = 0.0


def _cardinal(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _cardinal(n % 100))
    parts, k = [], 0
    while n:
        n, r = divmod(n, 1000)
        if r:
            parts.append((_cardinal(r) + " " + _BIG[k]).strip())
        k += 1
    return " ".join(reversed(parts))


def _digits(s: str) -> str:
    """One by one. The voice repeats some in a long run ("three point four four one"), unless commas part them."""
    return (", " if len(s) > 2 else " ").join(_ONES[int(c)] for c in s)


def _number(s: str, ordinal: bool = False) -> str:
    plain = s.replace(",", "")
    whole, _, frac = plain.partition(".")
    if frac or not whole:
        return (_cardinal(int(whole)) if whole else "zero") + " point " + _digits(frac)
    n = int(whole)
    if n >= 10 ** 18 or (len(whole) > 1 and whole[0] == "0"):
        return _digits(whole)
    hi, lo = divmod(n, 100)
    if len(plain) == 4 and "," not in s and not ordinal and (hi % 10 or lo >= 10):
        # 1965, 1024, 1500, 1905: the way people read four bare digits
        return _cardinal(hi) + (" hundred" if lo == 0 else (" oh " if lo < 10 else " ") + _cardinal(lo))
    out = _cardinal(n)
    if ordinal:
        *head, last = out.split()
        last = _ORD.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
        out = " ".join([*head, last])
    return out


def _plain_tokens(s: str, off: int, warned: set) -> list[_Tok]:
    """Tokens of `s`, which holds no markers and starts at `off` in the original text."""
    ms = list(_LEX.finditer(s))
    T = [m.group() for m in ms] + ["", "", "", ""]
    K = [{"ord": "num"}.get(m.lastgroup, m.lastgroup) for m in ms] + ["end"] * 4
    out: list[_Tok] = []
    calls: list[bool] = []  # open brackets: is it the bracket of f(x)?

    def add(k, k2=None, say="", punct=""):
        out.append(_Tok(off + ms[k].start(), off + ms[k2 or k].end(), say, punct=punct))

    k = 0
    while k < len(ms):
        kind, t, nt = K[k], T[k], T[k + 1]
        before = K[k - 1] if k else "start"             # kind of the item just before: "ws" means a space
        said = bool(out and out[-1].say) and before not in ("ws", "para", "start")
        end = k
        if kind == "ws":
            pass
        elif kind == "para":
            add(k, punct="¶")
        elif kind == "num":
            say = _number(ms[k]["num"], bool(ms[k]["ord"]))
            if said and out[-1].say in ("dollars", "pounds", "euros"):                       # $5
                unit, i0 = out[-1].say, out.pop().i0
                whole, _, cents = t.partition(".")
                if len(cents) == 2:
                    say, cents = _number(whole or "0"), f" and {_number(cents.lstrip('0') or '0')} cents"
                else:
                    cents = ""
                add(k, say=f"{say} {unit[:-1] if say == 'one' else unit}{cents}")
                out[-1].i0 = i0
            elif nt in ("x", "×") and K[k + 2] == "num":                                      # 2x2, 3×3
                end = k + 2
                add(k, end, f"{say} by {_number(T[end])}")
            elif (nt == "/" and t.isdigit() and T[k + 2].isdigit() and int(t) < 20 and 2 <= int(T[k + 2]) <= 10
                  and T[k + 3] != "/" and before != "sym"):                                   # 1/2, 3/4
                end = k + 2
                d = int(T[end])
                name = {2: "half", 4: "quarter"}.get(d) or _number(str(d), True)
                add(k, end, f"{say} {name if t == '1' else 'halves' if d == 2 else name + 's'}")
            elif nt == ":" and K[k + 2] == "num":                                             # 3:30, 2:1
                end = k + 1
                add(k, say=say + (" to" if len(T[k + 2]) == 1 else ""))
            elif nt == "s" and K[k + 1] == "word":                                            # 1980s
                end = k + 1
                add(k, end, say[:-1] + "ies" if say.endswith("y") else say + "s")
            elif K[k + 1] == "word" and (len(nt) <= 2 or nt.lower() == "pi") and not ms[k]["ord"]:
                end = k + 1                                                                   # 2x, 3D, 10ms
                add(k, end, f"{say} {_letters(nt)}")
            elif nt in ("%", "°"):
                end = k + 1
                add(k, end, f"{say} {_SYMBOL[nt]}")
            else:
                add(k, say=say)
        elif kind == "abbr":
            add(k, say=_ABBR.get(t.lower()) or " ".join(c.upper() for c in t if c != "."))
            if t.lower() == "etc." and (K[k + 1] == "end" or T[k + 2][:1].isupper()):
                out.append(_Tok(out[-1].i1 - 1, out[-1].i1, punct="."))
        elif kind == "word":
            base = unicodedata.normalize("NFKC", t.replace("’", "'"))
            for c in base:
                if c not in _GREEK and c != "'" and "LATIN" not in unicodedata.name(c, "") and unicodedata.combining(c) == 0:
                    warned.add(c)
                    base = base.replace(c, "")
            say = " ".join("".join(f" {_GREEK[c]} " if c in _GREEK else c for c in base).split())
            if base in _FUNCS and base not in LEXICON or base in ("cos", "ln"):
                arg = T[k + 2] if K[k + 1] == "ws" else nt
                if nt == "(" or base not in ("sin", "tan", "exp") or len(arg) == 1 or arg in _GREEK.values():
                    say = _FUNCS[base]
            if base == "th" and T[k - 1] == "-" and said and len(out[-1].say) == 1:            # k-th
                out[-1].say, out[-1].i1 = out[-1].say + "th", off + ms[k].end()
            elif say:
                if nt == "(" and T[k + 2] != ")" and (len(t) <= 2 or base in _FUNCS):         # f(x), O(N log N)
                    say += " of"
                add(k, say=say)
        elif kind == "dots":
            add(k, punct="…")
        elif kind == "dash":
            prev, after = (out[-1].say if out else ""), T[k + 2]
            mathy = t == "-" and out and not out[-1].punct and (len(prev) == 1 or s[ms[k].start() - 2:][:1].isdigit())
            if mathy and (len(after) == 1 or K[k + 2] == "num"):
                add(k, say="minus")                                                           # x - 1
            else:
                add(k, punct="—")
        elif t in ("(", "[", "{"):
            calls.append(before in ("word", "sym") and said)
            if not calls[-1] and t != "{":
                add(k, punct="(")
        elif t in (")", "]", "}"):
            if not (calls.pop() if calls else False) and t != "}":
                add(k, punct=")")
        elif t == "^" and said:
            brace = nt in ("{", "(")
            e = k + 2 if brace else k + 1
            if T[e] in ("2", "3") and (not brace or T[e + 1] in ("}", ")")):
                end = e + 1 if brace else e
                add(k, end, "squared" if T[e] == "2" else "cubed")
            else:
                add(k, say="to the")
        elif t in _SUPS:
            while T[end + 1] in _SUPS and T[end + 1]:
                end += 1
            sup = [_SUPS[c] for c in T[k:end + 1]]
            digits = "".join(c for c in sup if c.isdigit())
            add(k, end, " ".join(["to the", *(c for c in sup if not c.isdigit()), *([_number(digits)] if digits else [])]))
        elif t in _SUBS:
            add(k, say=_SUBS[t] if t == "ₙ" else _ONES[int(_SUBS[t])])
        elif t in "-‐‑−–" and (K[k + 1] == "num" or len(nt) == 1 and K[k + 1] == "word") and (
                not said or before == "sym" or before == "word" and len(T[k - 1]) == 1 and K[k + 1] == "num"):
            add(k, say="minus")                                                               # -1, N-1, (-x)
        elif t in "-–−" and said and before == "num" and K[k + 1] == "num":
            if t != "-" or "-" not in (T[k + 2], T[k - 2] if k > 1 else ""):
                add(k, say="minus" if t == "−" else "to")                                     # 10–20, but 3-4-5
        elif t == "/" and said:
            if len(nt) == 1 or K[k + 1] == "num":
                add(k, say="over")                                                            # N/2, but and/or
        elif t == "!" and said and before == "word" and len(T[k - 1]) == 1 and T[k - 1] not in "Ia":
            add(k, say="factorial")                                                           # n!
        elif t in "'′’" and said and len(out[-1].say) == 1:
            add(k, say="prime")                                                               # f'
        elif t in ("$", "£", "€"):
            if K[k + 1] == "num":
                add(k, say=_SYMBOL[t])
        elif t in _SYMBOL:
            add(k, say=_SYMBOL[t])
        elif t == '"':
            add(k, punct="“" if before in ("ws", "para", "start") or out and out[-1].punct in ("(", "—") else "”")
        elif t in _PUNCT:
            if _PUNCT[t]:
                add(k, punct=_PUNCT[t])
        elif unicodedata.category(t[0]) not in ("Mn", "Cf", "Cc"):
            warned.add(t)
        k = end + 1
    return out


def _letters(s: str) -> str:
    """A short unit glued to a number: 2x, 3D, 10ms, 5km."""
    units = {"ms": "milliseconds", "km": "kilometers", "cm": "centimeters", "mm": "millimeters", "kg": "kilograms",
             "hz": "hertz", "gb": "gigabytes", "mb": "megabytes", "kb": "kilobytes", "pi": "pi", "th": "th"}
    return units.get(s.lower()) or " ".join(_GREEK.get(c) or c.upper() for c in s)


def _tokens(text: str) -> list[_Tok]:
    toks: list[_Tok] = []
    warned: set = set()
    pos = 0
    for m in _MARK.finditer(text):
        toks += _plain_tokens(text[pos:m.start()], pos, warned)
        if m.group(1):
            toks.append(_Tok(m.start(), m.end(), gap=float(m.group(1))))
        else:
            i0, i1 = m.span(2)
            how = m.group(3).strip()
            if len(how) > 1 and how[0] == how[-1] == "/":  # phonemes, from an older script
                warnings.warn(f"voice: {m.group()} gives phonemes, which this voice can't read; write it as it sounds, "
                              f"like [Cooley](Kooley). Saying {m.group(2)!r} as spelled.", stacklevel=3)
                toks += _plain_tokens(m.group(2), i0, warned)
            else:
                toks.append(_Tok(i0, i1, say=" ".join(x.say for x in _plain_tokens(how, 0, warned) if x.say)))
        pos = m.end()
    toks += _plain_tokens(text[pos:], pos, warned)
    if warned:
        names = ", ".join(f"{c!r} ({unicodedata.name(c[0], 'unnamed')})" for c in sorted(warned))
        warnings.warn(f"voice: cannot say {names}; skipped. Write it as words.", stacklevel=3)
    return toks


# ---------------------------------------------------------------- tokens -> the text the model reads

# Phonon knows , . ? ! and ... and drops every other mark without a pause. The marks are the same for every voice: LTK makes the pauses.
_READ = {"—": ",", ";": ",", ":": ",", "…": "...", "(": ",", ")": ",", "“": "", "”": "", "¶": ""}
_FOLD = str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "ı": "i", "ß": "ss", "æ": "ae", "Æ": "Ae", "œ": "oe", "Œ": "Oe",
                       "ð": "th", "þ": "th", "É": "E", "é": "\1"})


# Phonon often swallows a letter on its own ("e to the s t"), so it gets it as a word.
_NAMES = dict(zip("BCDEFGHIJKLMNOPQRSTUVWXYZ", "bee see dee ee eff gee aitch eye jay kay ell em N oh pea queue ar ess tee yoo vee "
                  "double-you ex why zee".split()))


def _plain(w: str) -> str:
    """Without accents: the model knows only é."""
    w = unicodedata.normalize("NFD", w.translate(_FOLD))
    return "".join(c for c in w if not unicodedata.combining(c)).replace("\1", "é")


def _entry(w: str, phonon=True) -> str | None:
    """The respelling of a word, also of its plural or possessive, and with or without accents."""
    for v in dict.fromkeys((w, _plain(w), _plain(w).replace("é", "e"))):
        for stem, end in ((v, ""), (v[:-2], "'s") if v.endswith("'s") else (v, ""), (v[:-1], "s") if v.endswith("s") else (v, "")):
            how = LEXICON.get(stem) or LEXICON.get(stem.lower()) or phonon and (_PHONON.get(stem) or _PHONON.get(stem.lower()))
            if how:
                return how + end
    return None


def _respell(w: str, phonon=True) -> str:
    if not phonon:
        return _entry(w, False) or w.strip(",")             # the commas part digits, which only Phonon needs
    return _entry(w) or (_NAMES.get(w.upper()) if w != "I" else None) or _plain(w)


def _is_letter(toks, i) -> bool:
    """Is this "a" the letter, as in "a squared" or "matrix A", and not the article?"""
    after = toks[i + 1:i + 3]
    if not after or after[0].punct or after[0].gap or after[0].say in ("squared", "cubed", "equals", "is", "over", "to the", "to", "and", "or"):
        return True
    if after[0].say in ("plus", "minus", "times"):
        return len(after) < 2 or after[1].say not in ("sign", "signs", "table", "tables")
    before = next((tk for tk in reversed(toks[:i]) if not tk.gap), None)
    return toks[i].say == "A" and before is not None and (bool(before.say) or before.punct == ",")


def _script(toks, phonon=True):
    """The text of a run of tokens as a voice gets it, and for each character its token's index (-1: none)."""
    s, own = "", []
    for i, tk in enumerate(toks):
        if tk.say:
            letter = tk.say in ("a", "A") and _is_letter(toks, i)
            piece, o = ("ay" if phonon else "A") if letter else " ".join(_respell(w, phonon) for w in tk.say.split()), i
            if s:
                s, own = s + " ", own + [-1]
        else:
            piece, o = _READ.get(tk.punct, tk.punct), -1
            if not s or not s[-1].isalnum():  # one mark at a time, never first
                piece = ""
        s += piece
        own += [o if c.isalnum() else -1 for c in piece]
    if s and s[-1].isalnum():
        s, own = s + ".", own + [-1]
    return s, own


def _chunks(toks, limit=170, hard=300):
    """Split into runs of whole sentences of about `limit` letters; one longer than `hard` breaks at a comma."""
    sents, cur = [], []
    for i, tk in enumerate(toks):
        cur.append(i)
        nx = toks[i + 1] if i + 1 < len(toks) else None
        if tk.punct in (".", "!", "?", "…", "¶") and nx and nx.punct not in (".", "!", "?", "…", "”", ")", "¶"):
            sents.append(cur)
            cur = []
        elif tk.punct in ("”", ")", "¶") and i and toks[i - 1].punct in (".", "!", "?", "…") and nx:
            sents.append(cur)
            cur = []
    if cur:
        sents.append(cur)

    def size(ix):
        return len(_script([toks[i] for i in ix])[0])

    out = []
    for s in sents:
        while size(s) > hard:
            cum, best, comma = 0, max(1, len(s) // 2), None
            for n, i in enumerate(s[:-1]):
                cum += len(toks[i].say) + 1
                if cum > hard * 0.8:
                    best = comma or n + 1
                    break
                if toks[i].punct and toks[i].punct in ",;:—":
                    comma = n + 1
            out.append(s[:best])
            s = s[best:]
        if out and size(out[-1]) + size(s) <= limit + (60 if size(s) < 40 and limit > 1 else 0):  # short ones sound poor alone
            out[-1] = out[-1] + s
        else:
            out.append(s)
    return [c for c in out if any(toks[i].say for i in c)]


# ---------------------------------------------------------------- text -> audio

_lock = threading.RLock()


def ready() -> bool:
    """Can the voice in use record now, without a download or a key?"""
    from ltk.voices.phonon import here
    v = voices.get()
    return here(v.model) if v.kind == "phonon" else not v.problem()


def unload():
    """Free the model."""
    with _lock:
        voices.close()


def _keep(text, v, take):
    return os.path.join(CACHE_DIR, "takes", hashlib.sha256(json.dumps([v.identity(), text, take], sort_keys=True).encode()).hexdigest()[:24] + ".npz")


def _said(text, v, take):
    """(sound, words) of one take. Phonon says it again when asked; of any other voice each take is kept as it came, at once: so nothing is
    paid for twice, and what was recorded before an interruption isn't lost."""
    if v.kind == "phonon":
        return v.speak(text, take)
    import zipfile

    import numpy as np
    path = _keep(text, v, take)
    try:
        with np.load(path) as z:
            return z["wav"].astype(np.float32) / 32767, json.loads(str(z["words"]))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        pass
    wav, words = v.speak(text, take)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "wb") as f:
        np.savez_compressed(f, wav=(np.clip(wav, -1, 1) * 32767).round().astype(np.int16), words=json.dumps(words))
    os.replace(tmp, path)
    return wav, words


def _infer(text, heard, v, take):
    """The sound of a text, and either the time of each letter of `heard` (the same words, spelled as they sound) as [(index, start, end)] and
    the aligner's doubt, or the engine's own words as [(word, start, end)] and None."""
    from ltk.align import align
    wav, words = _said(text, v, take)
    if words and v.entry.get("times") == "own":
        return wav, words, None
    return wav, *align(wav, heard, v.kind != "phonon")


def _spans(own, letters):
    """{token index: [start, end]} from the times of the letters."""
    span = {}
    for i, a, b in letters:
        if own[i] >= 0:
            span.setdefault(own[i], [a - LAG, 0.0])[1] = b - LAG
    return span


def _own(text, own, words, late=0.0):
    """{token index: [start, end]} from an engine's own words, which may be split, joined or spelled in another way: letters are
    matched to letters, and one without a match gets its place between its neighbours. None if too few match."""
    import difflib

    import numpy as np
    a = [(c.lower(), o) for c, o in zip(text, own) if o >= 0]
    b = []
    for w, t0, t1 in words:
        letters = [c.lower() for c in w if c.isalnum()]
        b += [(c, t0 + (t1 - t0) * k / len(letters), t0 + (t1 - t0) * (k + 1) / len(letters)) for k, c in enumerate(letters)]
    if not a or not b:
        return None
    ix, t0, t1 = [], [], []
    for m in difflib.SequenceMatcher(None, "".join(c for c, _ in a), "".join(c for c, *_ in b), autojunk=False).get_matching_blocks():
        for k in range(m.size):
            ix.append(m.a + k), t0.append(b[m.b + k][1] - late), t1.append(b[m.b + k][2] - late)
    if len(ix) < 0.8 * len(a) or any(q < p - 1e-6 for p, q in zip(t0, t0[1:])):
        return None
    span = {}
    for (_, o), p, q in zip(a, np.interp(range(len(a)), ix, t0), np.interp(range(len(a)), ix, t1)):
        span.setdefault(o, [max(0.0, float(p)), 0.0])[1] = max(0.01, float(q))
    return span


def _odd(toks, span, natural=1.0) -> float:
    """How unlike the words the clip's timing is: 0 is fine. Now and then the model repeats words ("side to side to side")
    or drops one; the aligner then stretches a neighbour over the extra sound, or finds no room for the word."""
    want = sum(_word_secs(tk.say, False) for tk in toks if tk.say) * natural
    r = sum(b - a for a, b in span.values()) / max(want, 0.01)  # 0.67 to 0.99 in good clips: gaps between words don't count
    bad = max(0.0, r - 1.1, 0.6 - r) if len(span) > 3 else 0.0
    for i, (a, b) in span.items():
        w = _word_secs(toks[i].say, True) * natural
        bad += 0.5 * (b - a > 1.8 * w + 0.15) + 0.5 * (b - a < 0.13 * w and toks[i].say.lower() not in _SMALL)
    return bad


def _take(toks, v, tries):
    """The first of several takes whose words come out right, or the best of them: (sound, spans, how wrong)."""
    import numpy as np
    s, own = _script(toks, v.respell)
    heard, hears = (s, own) if v.respell else _script(toks)
    best = trouble = last = None
    for take in range(1, tries + 1):
        try:
            wav, times, doubt = _infer(s, heard, v, take)
        except (BadSound, ValueError) as e:
            trouble = e
            continue
        span = _own(s, own, times, v.entry.get("lag", 0.0)) if doubt is None else _spans(hears, times)
        if span is None:                                    # the engine's times are for other words: listen for these ones
            from ltk.align import align
            times, doubt = align(wav, heard, True)
            span = _spans(hears, times)
        bad = _odd(toks, span, v.natural) + max(0.0, (doubt or 0) - 5) / 10
        if best is None or bad < best[2]:
            best = wav, span, bad
        if not bad or last is not None and v.kind != "phonon" and np.array_equal(last, wav):  # good, or a voice that says it the same way every time
            break
        last = wav
    if best is None:
        raise NoVoice(f"{v.about} gave {trouble} for {s!r}, {tries} times over. Try the voice alone: ltk voices test")
    return best


def _tempo(wav, k: float):
    """The same speech `k` times as fast, at the same pitch."""
    from fractions import Fraction

    import av
    import numpy as np
    if abs(k - 1) < 1e-3:
        return wav
    g = av.filter.Graph()
    chain = [g.add_abuffer(sample_rate=SR, format="flt", layout="mono", time_base=Fraction(1, SR)), g.add("atempo", f"{k:.4f}"),
             g.add("aformat", "sample_fmts=flt:channel_layouts=mono"), g.add("abuffersink")]
    g.link_nodes(*chain).configure()
    f = av.AudioFrame.from_ndarray(np.ascontiguousarray(wav, np.float32)[None], format="flt", layout="mono")
    f.sample_rate, f.pts, f.time_base = SR, 0, Fraction(1, SR)
    g.push(f)
    g.push(None)
    out = []
    while True:
        try:
            out.append(g.pull().to_ndarray().reshape(-1))
        except (av.error.EOFError, av.error.BlockingIOError):
            break
    return np.concatenate(out)


def _env(wav, hop=120):
    """RMS envelope, 5 ms steps, dBFS."""
    import numpy as np
    n = len(wav) // hop
    e = np.sqrt(np.mean(wav[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    e = np.convolve(e, np.ones(3) / 3, "same")
    return 20 * np.log10(e + 1e-9)


def _gate(wav, loud):
    """Fade the hiss out of the pauses, so that they match the silence added to them."""
    import numpy as np
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    open_ = maximum_filter1d(loud.astype(np.float32), 21, origin=0)  # open 50 ms before a sound, and as long after it
    g = uniform_filter1d(0.03 + 0.97 * open_, 9)
    at = (np.arange(len(loud)) + 0.5) * 120
    return wav * np.interp(np.arange(len(wav)), at, g).astype(np.float32)


def _pause(marks, speed):
    """Silence between two words, from the marks between them: (least total, extra on top)."""
    return max([PAUSE.get(tk.punct, 0) for tk in marks] or [0]) / speed, sum(tk.gap for tk in marks)


def _pace(v) -> float:
    """The tempo at which a voice speaks as fast as the built-in one, as far as it can be stretched without harm."""
    return min(max(RATE * v.natural, STRETCH[0]), STRETCH[1])


def _speak(toks, wav, span, k, speed):
    """One chunk, k times as fast: its audio cut into pieces at the pauses, as [(samples, silence after it)], and its words as
    [(index, start, end)] in the time of the joined pieces."""
    import numpy as np
    h = PAD_HEAD + 0.02                                 # the model's audio starts and ends on the words
    wav = np.pad(_tempo(wav, k), (round(h * SR), round((PAD_TAIL + 0.02) * SR)))
    span = {i: [a / k + h, b / k + h] for i, (a, b) in span.items()}
    env = _env(wav)                                     # 200 values a second
    top = np.percentile(env, 95)
    hiss = np.percentile(env[env > -90], 4)             # pauses aren't silent, and a breath before a word is ~30 dB down
    loud, voiced = env > min(max(top - 38, hiss + 7), top - 30), env > top - 23
    voiced &= np.lib.stride_tricks.sliding_window_view(np.pad(voiced, (0, 7), mode="edge"), 8).mean(-1) > 0.8  # 40 ms of it, not a peak in a breath

    def attack(q):                                      # sound begins at q: a breath, or already the word?
        up = np.flatnonzero(voiced[q:q + 130])
        return q / 200 if not len(up) or up[0] <= 12 else (q + up[0]) / 200 - 0.03

    if not loud.any():
        loud[:] = True
    wav = _gate(wav, loud)
    ix = sorted(span)
    onset, end = np.flatnonzero(loud)[[0, -1]] / 200
    end += 0.005
    span[ix[0]][0] = min(attack(round(onset * 200)), span[ix[0]][1] - 0.03)
    span[ix[-1]][1] = max(end, span[ix[-1]][0] + 0.03)

    cuts = []                                           # (time, silence to add)
    for x, y in zip(ix, ix[1:]):
        marks = toks[x + 1:y]
        want, extra = _pause(marks, speed)
        if not want and not extra:
            continue
        lo, hi = int(sum(span[x]) * 100), int(sum(span[y]) * 100)  # from the middle of x to the middle of y
        quiet, n = (0, 0), 0                            # the longest silence there: (length, its end)
        for q in range(lo, min(hi, len(loud))):
            n = 0 if loud[q] else n + 1
            quiet = max(quiet, (n, q + 1))
        n, q1 = quiet
        if n >= 8:                                      # 40 ms or more: the words touch it exactly
            span[x][1], span[y][0] = (q1 - n) / 200, min(attack(q1), span[y][1] - 0.03)
            where = (q1 - n / 2) / 200
        else:                                           # the model ran on: part the words at the quietest point
            lo, hi = round(span[x][1] * 200) - 8, round(span[y][0] * 200) + 1
            where = (lo + int(np.argmin(env[lo:hi]))) / 200 if 0 <= lo < hi <= len(env) else span[x][1]
            span[x][1], span[y][0] = max(where, span[x][0] + 0.02), where
        add = extra + max(0.0, want - n / 200)
        if add > 0.01:
            cuts.append((where, add))

    a, b = max(0.0, onset - PAD_HEAD), min(len(wav) / SR, end + PAD_TAIL)
    pieces, words, pos, shift = [], [], a, -a
    todo = list(ix)
    for where, add in [*cuts, (b, 0.0)]:
        piece = wav[round(pos * SR):round(where * SR)].copy()
        n = min(96, len(piece) // 2)                    # 4 ms fades, so that no cut clicks
        if n:
            ramp = np.linspace(0, 1, n, dtype=np.float32)
            piece[:n] *= ramp
            piece[-n:] *= ramp[::-1]
        pieces.append((piece, add))
        while todo and (span[todo[0]][0] < where or where == b):
            i = todo.pop(0)
            words.append((i, span[i][0] + shift, span[i][1] + shift))
        pos, shift = where, shift + add
    return pieces, words


def _render(text: str, toks, v, speed: float):
    import numpy as np
    audio, words, n, done = [], [], 0, 0                # n samples so far; tokens before `done` are accounted for

    def silence(sec):
        nonlocal n
        audio.append(np.zeros(round(max(0.0, sec) * SR), np.float32))
        n += len(audio[-1])

    todo = _chunks(toks, v.limit, v.hard)
    while todo:
        ix = todo.pop(0)
        chunk = [toks[i] for i in ix]
        parts = _chunks(chunk, 1, v.hard) if v.kind != "phonon" else []
        wav, span, bad = _take(chunk, v, 1 if len(parts) > 1 and v.paid else v.takes)
        if bad > 0.3 and len(parts) > 1:                # try again sentence by sentence: in a short text the words are easier to find
            todo[:0] = [[ix[i] for i in p] for p in parts]
            continue
        if bad > 0.3:
            warnings.warn(f"voice: words may be repeated or missing in {_script(chunk)[0]!r}. Listen to it; rewording usually helps.", stacklevel=2)
        if v.kind != "phonon":
            wav = wav * _gain(wav)                      # a service may send each piece at another loudness
        pieces, said = _speak(chunk, wav, span, speed * _pace(v), speed)
        want, extra = _pause(toks[done:ix[said[0][0]]], speed)
        silence(extra + (max(want, 0.1) - PAD_HEAD - PAD_TAIL if done else 0))
        t0 = n / SR
        for i, a, b in said:
            tk = toks[ix[i]]
            words.append(Word(text[tk.i0:tk.i1], float(t0 + a), float(t0 + b), tk.i0, tk.i1))
        for piece, gap in pieces:
            audio.append(piece)
            n += len(piece)
            silence(gap)
        done = ix[said[-1][0]] + 1
    silence(sum(tk.gap for tk in toks[done:]))
    return _level(np.concatenate(audio)), words


def _gain(wav):
    """What brings the speech to LOUDNESS, by its gated RMS."""
    import numpy as np
    n = len(wav) // 1200
    p = np.mean(wav[:n * 1200].reshape(n, 1200) ** 2, axis=1)
    if not n or p.max() < 1e-9:
        return 1.0
    p = p[p > p.max() * 1e-3]
    p = p[p > p.mean() * 0.1]
    return 10 ** (LOUDNESS / 20) / np.sqrt(p.mean())


def _level(wav):
    """To LOUDNESS, then a soft knee that keeps peaks under PEAK."""
    import numpy as np
    wav = wav * _gain(wav)
    knee = 0.6
    a = np.abs(wav)
    over = a > knee
    wav[over] = np.sign(wav[over]) * (knee + (PEAK - knee) * np.tanh((a[over] - knee) / (PEAK - knee)))
    return wav


# ---------------------------------------------------------------- cache

def _key(text, voice, speed):
    v = voices.get(voice)
    lex = {w: how for w in re.findall(r"[^\W\d_]+", text) if (how := _entry(w, v.respell))}
    who = [v.repo, v.voice.lower()] if v.kind == "phonon" else [*v.identity(), round(v.natural, 3), v.entry.get("times", ""), v.entry.get("lag", 0.0)]
    tag = json.dumps([VERSION, *who, round(float(speed), 3), text, lex], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(tag.encode()).hexdigest()[:24]


def _read(text, key) -> Clip | None:
    base = os.path.join(CACHE_DIR, key)
    try:
        with open(base + ".json", encoding="utf-8") as f:
            d = json.load(f)
        if not os.path.exists(base + ".wav"):
            return None
        return Clip(text, base + ".wav", d["dur"], [Word(*w) for w in d["words"]], False)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write(text, key, wav, words, voice, speed) -> Clip:
    import wave

    import numpy as np
    os.makedirs(CACHE_DIR, exist_ok=True)
    base = os.path.join(CACHE_DIR, key)
    pcm = (np.clip(wav, -1, 1) * 32767).round().astype("<i2")
    dur = round(len(pcm) / SR, 4)
    tmp = f"{base}.{os.getpid()}.{threading.get_ident()}.tmp"
    with wave.open(tmp, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(pcm.tobytes())
    os.replace(tmp, base + ".wav")
    rows = [[w.text, round(w.start, 3), round(w.end, 3), w.i0, w.i1] for w in words]
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"text": text, "voice": voice, "speed": speed, "dur": dur, "words": rows}, f, ensure_ascii=False)
    os.replace(tmp, base + ".json")
    return Clip(text, base + ".wav", dur, [Word(*r) for r in rows], False)


@contextlib.contextmanager
def _one_process():
    """One narrating process at a time: two models at once do not fit an 8 GB machine. Not reentrant."""
    from ltk.system import locked
    os.makedirs(CACHE_DIR, exist_ok=True)
    with _lock, open(os.path.join(CACHE_DIR, ".lock"), "w") as f:
        with locked(f, lambda: print("ltk: waiting for another narration to finish", file=sys.stderr, flush=True)):
            yield


# ---------------------------------------------------------------- the interface

def cached(text, *, voice="", speed=1.0) -> Clip | None:
    """The clip if it is already on disk."""
    return _read(text, _key(text, voice, speed))


def synth(text, *, voice="", speed=1.0) -> Clip:
    """Speak `text`. Cached on disk; loads the model only on a miss. For several texts use synth_many."""
    return cached(text, voice=voice, speed=speed) or synth_many([text], voice=voice, speed=speed)[0]


def _pieces(text, v):
    toks = _tokens(text)
    return [_script([toks[i] for i in ix], v.respell)[0] for ix in _chunks(toks, v.limit, v.hard)]


def bill(texts, *, voice="", speed=1.0) -> tuple:
    """(letters, dollars) that recording these would send and cost, without what is on disk already. Dollars are None if unknown."""
    v = voices.get(voice)
    new = [t for t in dict.fromkeys(texts) if not cached(t, voice=v, speed=speed)]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        n = sum(len(s) for s in {s for t in new for s in _pieces(t, v)} if not os.path.exists(_keep(s, v, 1)))
    return n, v.price(n, n / 14)            # about 14 letters a second


def synth_many(texts, *, voice="", speed=1.0, progress=None) -> list[Clip]:
    """Speak several texts with one model load. `progress(done, total, clip)` is called after each."""
    texts, v, out = list(texts), voices.get(voice), []

    def finish(clip):
        out.append(clip)
        if progress:
            progress(len(out), len(texts), clip)

    have = [cached(t, voice=v, speed=speed) for t in texts]
    if all(have):
        for clip in have:
            finish(clip)
        return out
    if v.problem():
        raise NoVoice(v.problem())
    with _one_process():
        if v.kind != "phonon" and "natural" not in v.entry:
            from ltk.voices.menu import measure
            measure(v)                      # a voice that was never tested here
        new = [t for t in dict.fromkeys(texts) if not cached(t, voice=v, speed=speed)]
        with _together([s for t in new for s in _pieces(t, v)] if v.at_once > 1 else [], v) as wait:
            for t in texts:
                clip = cached(t, voice=v, speed=speed)
                if not clip:
                    for s in _pieces(t, v) if v.at_once > 1 else ():
                        wait(s)
                    clip = _write(t, _key(t, v, speed), *_render(t, _tokens(t), v, speed), v.voice if v.kind == "phonon" else v.name, speed)
                finish(clip)
    return out


@contextlib.contextmanager
def _together(pieces, v):
    """Ask a service for the first take of several pieces at once; gives a function that waits for one of them."""
    from concurrent.futures import ThreadPoolExecutor
    v.stop.clear()
    pool = ThreadPoolExecutor(max(1, v.at_once))
    jobs = {s: pool.submit(_said, s, v, 1) for s in dict.fromkeys(pieces)}

    def wait(s):
        try:
            jobs[s].result()
        except BadSound:                    # _take asks again
            pass
    try:
        yield wait
    except BaseException:
        v.stop.set()                        # no new requests; what was asked for already still arrives, and is kept
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


# ---------------------------------------------------------------- estimate

# Seconds, fitted to 200 synthesized lines: per word, syllable, consonant, spelled letter; before a pause; if a
# small unstressed word. _HOLD: the pauses that synth makes on average (PAUSE is only the least).
# On 100 other lines: 4% off on a typical one, 1% in total.
_EST = (0.142, 0.071, 0.037, 0.243, 0.083, -0.126)
_HOLD = {**PAUSE, ",": 0.42, ".": 0.66, "?": 0.72, ";": 0.47, ":": 0.47, "—": 0.45}
_SMALL = set("a an the of to in is it and or by as at on we i that this be are was for with its so but if than then they "
             "you them has had did not".split())


def _word_secs(say: str, final: bool) -> float:
    word, syl, cons, letter, last, small = _EST
    total = last if final else 0.0
    for w in " ".join(_entry(w) or w for w in say.split()).split():
        if len(w) == 1 and w not in "aI" or w.isupper() and 1 < len(w) <= 5:
            total += letter * len(w)
            continue
        if w[-1] == ",":
            w, total = w[:-1], total + 0.2              # between digits
        w = w.lower()
        vowels = re.findall(r"[aeiouy]+", re.sub(r"(?<=[^aeiouyl])e(s|d)?$", "", w))
        total += word + syl * max(1, len(vowels)) + cons * len(re.findall(r"[^aeiouy']", w)) + small * (w in _SMALL)
    return max(total, 0.06)


def estimate(text, *, voice="", speed=1.0) -> Clip:
    """The clip `synth` would make, guessed from the text alone. Same words, no model, no audio."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        toks = _tokens(text)
    v = voices.get(voice)
    t, words, i, speed = 0.0, [], 0, speed * _pace(v) / v.natural
    while i < len(toks):
        j = i                                           # the marks before the next word
        while j < len(toks) and not toks[j].say:
            j += 1
        marks = toks[i:j]
        t += sum(tk.gap for tk in marks)
        if j == len(toks):
            break
        t += max([_HOLD.get(tk.punct, 0) for tk in marks] or [0]) / speed if words else PAD_HEAD
        tk, after = toks[j], toks[j + 1] if j + 1 < len(toks) else None
        d = _word_secs(tk.say, not after or bool(after.gap or after.punct not in ("", "“", "”", "("))) / speed
        words.append(Word(text[tk.i0:tk.i1], round(t, 3), round(t + d, 3), tk.i0, tk.i1))
        t += d
        i = j + 1
    return Clip(text, None, round(t + (PAD_TAIL if words else 0), 3), words, True)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        c = synth(arg)
        print(json.dumps(asdict(c), ensure_ascii=False, indent=1))
