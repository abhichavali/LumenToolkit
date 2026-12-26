"""`ltk voices`: see, hear, choose and test voices, and keep the keys of services. Asks nothing except for a key, so agents can use it too."""
from __future__ import annotations

import getpass
import os
import re
import subprocess
import sys
import time

from .. import voices
from . import WINDOWS, NoVoice, phonon

HELLO = "Take the list, and flip it around. Every pair of numbers swaps places."
TRY = ("Take the list, and flip it around. Every pair of numbers swaps places, so eight of them need only three rounds. Why does that work? "
       "Because two times any whole number is even, and adding one, as we do here, always makes it odd. Now look at the yellow curve. "
       "It climbs slowly at first, then faster and faster, until it leaves the picture.")
HOW = """choose one:
  ltk voices use Hugh                                          built in
  ltk voices use openrouter/hexgrad/kokoro-82m/af_heart        a service; models and prices: ltk voices openrouter
  ltk voices use http://localhost:8880/v1 --model kokoro --voice af_heart     a speech server, on this computer or elsewhere
  ltk voices use my_voice.py                                   your own Python: def speak(text): return samples, rate
  ltk voices use --command piper -m en_US.onnx -f "{out}"      any program that writes a sound file
hear it first:  ltk voices hear Hugh        for one video only:  voice.use("Hugh") at the top of its file"""


def say(*a):
    print(*a, flush=True)


def dollars(x):
    return "price unknown" if x is None else "free" if not x else "under 1 cent" if x < 0.01 else f"about ${x:.2f}"


def show(a):
    v = voices.get()
    say(f"in use: {v.about}" + ("" if v.kind == "phonon" else f", by {v.kind}"))
    if v.problem():
        say(v.problem())
    for m, x in phonon.MODELS.items():
        say(f"{m}: {'on this computer' if phonon.here(m) else 'a download of %d MB' % x['megabytes'] + (', after a login' if x['login'] else '')}. {x['licence']}")
    for who, names in phonon.WHO.items():
        say(f"  {who}: {names}")
    mine = {n: e for n, e in voices.saved().items()}
    if mine:
        say("set up here: " + ", ".join(mine))
    say(HOW)


def openrouter(a):
    """The speech models, with prices; or the voices of one."""
    from .service import models
    all_ = models()
    want = " ".join(a.names[1:]).lower()
    if want in all_:
        m = all_[want]
        say(f"{want}: {price(want, m)}; " + ("sends its own word times" if m["timed"] else "LTK finds the word times"))
        say(f"voices: {', '.join(m['voices'])}" if m["voices"] else "It publishes no list of voices: take a name from its own page.")
        return say(f"next: ltk voices use openrouter/{want}/{m['voices'][0] if m['voices'] else 'VOICE'}")
    got = {k: m for k, m in all_.items() if want in k}
    if not got:
        raise NoVoice(f"No speech model at OpenRouter has {want!r} in its name. All of them: ltk voices openrouter")
    say("model, price of a 6-minute video, number of voices" + ("" if want else "   (your text goes to the company that runs the model)"))
    for k, m in sorted(got.items(), key=lambda x: (x[1]["price"][1] > 0, x[1]["price"][0])):
        say(f"  {k:40} {price(k, m):22} {len(m['voices']) or 'names not published'}{'  own word times' if m['timed'] else ''}")
    say("a model's voices: ltk voices openrouter MODEL")


def price(name, m):
    from .service import cost
    return dollars(cost(name, m["price"], 5000, 360))


def pick(a):
    """The voice that the words of the command mean: (name, entry)."""
    o = dict(model=a.model, voice=a.voice, python=a.python, command=a.command, called=a.name, zdr=a.zdr)
    o = {k: x for k, x in o.items() if x}
    if a.paid is not None:
        o["paid"] = a.paid
    if not a.names and "command" not in o:
        return None
    name = a.names[0] if a.names else ""
    if re.match(r"https?://", name) and not (a.model and a.voice):
        from .service import ask_server
        models, names = ask_server(name)
        if not a.model and len(models) == 1:
            o["model"] = models[0]
        elif names and not a.voice or models and not a.model:
            raise NoVoice("\n".join(x for x in (f"models there: {', '.join(models)}" if models else "", f"voices there: {', '.join(names)}" if names else "",
                                                f"Choose: ltk voices use {name} --model MODEL --voice VOICE") if x))
    return voices.find(name, **o)


def use(a):
    got = pick(a)
    if got is None or got[0] == "default":
        raise NoVoice("Which one? `ltk voices` lists them")
    name, entry = got
    v = voices.make(name, entry)
    if v.problem():
        raise NoVoice(v.problem())
    clip = test(v)
    voices.save(v.name, None if v.kind == "phonon" else v.entry, use=True)
    say(f"sample: {clip.path}")
    say(f"Every recording from now on uses {v.about}. Videos whose recordings are in another voice are recorded again at their next check or render. "
        "Back to the built-in voice: ltk voices use default")
    play(clip, a)


def standard(a):
    voices.save("", None, use=True)
    say(f"Every recording from now on uses the built-in voice, {voices.get().about}.")


def again(a):
    """Test a voice, the one in use if none is named, and keep what is measured."""
    got = pick(a)
    v = voices.make(*got) if got else voices.get()
    if v.problem():
        raise NoVoice(v.problem())
    clip = test(v, fresh=True)
    if v.kind != "phonon":
        voices.save(v.name, v.entry)
    say(f"sample: {clip.path}")
    play(clip, a)


def hear(a):
    from ltk import voice as V
    for n in a.names or [voices.get()]:
        v = voices.get(n)
        clip = V.synth(HELLO, voice=v)
        say(f"{v.about}: {clip.path}")
        play(clip, a)


def play(clip, a):
    """Aloud, for a person at a terminal; agents and scripts get the path only."""
    if a.quiet or not sys.stdout.isatty():
        return
    if WINDOWS:
        import winsound
        return winsound.PlaySound(clip.path, winsound.SND_FILENAME)
    for p in (["afplay"], ["paplay"], ["aplay", "-q"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
        try:
            return subprocess.run([*p, clip.path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            continue


def keys(a):
    """Keep a service's key, asked for without showing it."""
    place = (a.names[0] if a.names else "openrouter").rstrip("/")
    if place not in ("openrouter", "huggingface") and not re.match(r"https?://", place):
        raise NoVoice("The key goes in when LTK asks for it, not in the command. Say only whose it is: ltk voices key openrouter")
    if not sys.stdin.isatty():
        raise NoVoice(f"Only a person can type a key: run `ltk voices key {place}` in a terminal of your own" + (", or set OPENROUTER_API_KEY." if place == "openrouter" else "."))
    value = getpass.getpass(f"Key for {place} (it isn't shown; Enter alone removes the one kept here): ").strip()
    if re.search(r"\s|[^\x21-\x7e]", value):
        raise NoVoice("That isn't a key: it has spaces or odd characters in it. Nothing was kept.")
    if place == "huggingface":
        from huggingface_hub import login, logout
        try:
            login(token=value, add_to_git_credential=False) if value else logout()
        except Exception as e:                  # its message could hold the token
            raise NoVoice(f"Hugging Face didn't accept that ({type(e).__name__}). Nothing was kept.") from None
        return say("Logged in. Next: ltk voices use phonon-13m/Zoey" if value else "Logged out.")
    voices.save_key(place, value)
    say(f"Kept in {os.path.join(voices.folder(), 'keys.json')}, which only you can read." if value else "Removed.")


def setup(a):
    """For the installers: get the voice in use ready. Never asks, and never fails."""
    try:
        from ltk import voice as V
        v = voices.get()
        if v.kind != "phonon":
            say(f"voice: {v.about}" + (f". {v.problem()}" if v.problem() else ""))
            return
        V.synth("LTK is ready.", voice=v)
        V.unload()
        say(f"voice: {v.about}, on this computer. {phonon.MODELS[v.model]['licence']}. Others: ltk voices")
    except NoVoice as e:
        say(f"voice: not ready. {e}")
    except Exception as e:
        say(f"voice: not ready ({type(e).__name__}: {e}). Try again: ltk voices setup")


# ---------------------------------------------------------------- the test

def test(v, fresh=False):
    """Speak a few sentences, say how it went, and return them as a clip."""
    from ltk import voice as V
    r = {} if v.kind == "phonon" else measure(v, fresh)
    clip = V.synth(TRY, voice=v)
    pace = len(clip.words) / clip.dur * 60
    say(f"{v.about}: {pace:.0f} words a minute with the pauses" + (f" ({r['pace']} by itself: LTK {'slows it down' if r['pace'] > pace else 'speeds it up'})" if r and abs(r["pace"] / pace - 1) > 0.08 else ""))
    if r:
        say(f"word times: {r['how']}")
        if v.paid:
            cost = v.price(5000, 360)
            say(f"price: {'LTK does not know it' if cost is None else dollars(cost) + ' for a 6-minute video'}. LTK records only when you ask (`ltk voice`, `ltk render`), and says the price first")
    V.unload()
    return clip


def measure(v, fresh=False) -> dict:
    """What voice.py has to know about a voice to treat it like the built-in one; kept in its entry. Speaks TRY once."""
    import numpy as np

    from ltk import align as A
    from ltk import voice as V
    known = "natural" in v.entry and not fresh
    if not v.entry.get("format"):
        v.prepare()
    toks = V._tokens(TRY)
    t0, secs, work, span, doubts, apart, owns = time.time(), 0.0, 0.0, 0.0, [], [], 0
    want = 0.0
    for ix in V._chunks(toks, v.limit, v.hard):
        tk = [toks[i] for i in ix]
        s, own = V._script(tk, v.respell)
        heard, hears = V._script(tk)
        t = time.time()
        wav, words = V._said(s, v, 1)
        work, secs = work + time.time() - t, secs + len(wav) / V.SR
        letters, doubt = A.align(wav, heard, True)
        doubts.append(doubt)
        a = V._spans(hears, letters)
        b = V._own(s, own, words) if words else None
        if b:
            owns += 1
            apart += [b[i][0] - a[i][0] for i in a if i in b]
        for i in a:                                     # words inside phrases: from one start to the next, or to the end
            nxt = i + 1 if i + 1 in a else None
            span += (a[nxt][0] if nxt else a[i][1]) - a[i][0]
            want += V._word_secs(tk[i].say, not nxt)
    natural = round(float(min(max(span / want / BUILT_IN, 0.4), 2.5)), 3)
    lag = float(np.median(apart)) if apart else 0.0
    near = float(np.mean(np.abs(np.array(apart) - lag) < 0.08)) if apart else 0.0
    ok = max(doubts) < 5 or np.median(doubts) < 5
    if owns and near > 0.85 and abs(lag) < 0.2:
        v.entry.update(times="own", lag=round(lag, 3) if abs(lag) > 0.03 else 0.0)
        how = "from the voice itself; LTK's own ear agrees" + (f" once {abs(lag) * 1000:.0f} ms are taken off" if abs(lag) > 0.03 else "")
    else:
        v.entry.pop("times", None)
        v.entry.pop("lag", None)
        how = ("found by LTK" + (" (the voice's own didn't fit its sound)" if owns or words else "")) if ok else (
            "UNSURE. LTK can hardly find the words in this voice, so pictures may come early or late. Listen to the sample: is every word there, and nothing else?")
    if not known:
        v.entry.update(natural=natural, cost=round(max(0.05, work / max(secs, 1)), 2))
    if v.kind == "python":
        v.entry["code"] = v.identity()[1]       # its recordings stay valid if the file is moved
    return dict(how=how, pace=round(sum(len(tk.say.split()) for tk in toks if tk.say) / max(secs, 1) * 60), doubt=doubts, ok=ok, natural=natural)


BUILT_IN = 0.98         # Phonon 13M on TRY, mean of four voices (0.95 to 1.03): the length of its words over _word_secs


def main(a):
    words = {"use": use, "hear": hear, "test": again, "key": keys, "setup": setup, "openrouter": openrouter}
    if a.names and a.names[0] in words:
        fn = words[a.names[0]]
        if fn is not openrouter:
            a.names = a.names[1:]
        if fn is use and a.names[:1] == ["default"]:
            fn = standard
        return fn(a)
    if a.names or a.command:
        raise NoVoice("Say what to do with it: ltk voices use " + " ".join(a.names) + "   (or: hear, test)")
    return show(a)


def options(q):
    q.add_argument("names", nargs="*", metavar="use | hear | test | openrouter | key | setup")
    q.add_argument("--model", default="")
    q.add_argument("--voice", default="")
    q.add_argument("--name", default="", help="what to call it in LTK")
    q.add_argument("--python", default="", help="the Python that runs your voice file (default: .venv beside the file, else LTK's own)")
    q.add_argument("--paid", action="store_const", const=True, help="it costs money: record only when asked")
    q.add_argument("--free", dest="paid", action="store_const", const=False, help="it costs nothing, though it runs on another computer")
    q.add_argument("--zdr", action="store_true", help="OpenRouter: only providers that keep no data")
    q.add_argument("--quiet", action="store_true", help="don't play anything")
    q.add_argument("--command", nargs="...", help='the program and its arguments, last on the line; "{out}" stands for the sound file, "{text}" for the text (else it comes on standard input)')
    q.set_defaults(fn=main)
