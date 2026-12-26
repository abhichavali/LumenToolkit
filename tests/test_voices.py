"""python tests/test_voices.py [name ...]   Voices that aren't built in, against a stand-in service on this computer. Nothing goes over the network,
nothing is played, and the user's own choices and keys aren't read."""
import base64
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import warnings
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = tempfile.mkdtemp(prefix="ltk-voices-")
for k in ("LTK_VOICE_NAME", "LTK_VOICE", "OPENROUTER_API_KEY"):
    os.environ.pop(k, None)
os.environ.update(XDG_CONFIG_HOME=HOME, APPDATA=HOME, LTK_CACHE=os.path.join(HOME, "cache"))
sys.path.insert(0, os.path.join(HERE, ".."))
import numpy as np  # noqa: E402

import ltk.align  # noqa: E402
from ltk import cli, voice as V, voices  # noqa: E402
from ltk.system import NoLookup  # noqa: E402
from ltk.voices import menu, own, service  # noqa: E402

KEY = "sk-or-v1-not-a-real-key"
LINE = "Take the list, and flip it around."


def tones(text):
    """A tone for each word and a silence after each mark: (sound, [(word, start, end)], [(letter's index, start, end)])."""
    out, words, letters, n = [np.zeros(1200, np.float32)], [], [], 1200
    for m in re.finditer(r"\S+", text):
        ix = [i for i in range(*m.span()) if text[i].isalnum() or text[i] == "'"]
        k = int(V.SR * (0.09 + 0.045 * len(ix)))
        ramp = np.minimum(1, np.minimum(np.arange(k), np.arange(k)[::-1]) / 200)
        out.append((0.3 * np.sin(np.arange(k) * 2 * np.pi * 180 / V.SR) * ramp).astype(np.float32))
        words.append((m.group(), n / V.SR, (n + k) / V.SR))
        letters += [(i, (n + k * j / len(ix)) / V.SR, (n + k * (j + 1) / len(ix)) / V.SR) for j, i in enumerate(ix)]
        gap = 6000 if m.group()[-1] in ".?!" else 2400 if m.group()[-1] == "," else 0
        out.append(np.zeros(gap, np.float32))
        n += k + gap
    return np.concatenate(out), words, letters


def wav_bytes(x, rate=V.SR):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return f.getvalue()


class Service(BaseHTTPRequestHandler):
    """OpenRouter as its documentation describes it (read in December 2026). `plan` holds what to do wrong, one entry for each request."""
    asked, plan, seen_with = [], [], []
    lock = threading.Lock()

    def log_message(self, *a):
        pass

    def send(self, code, body, kind="application/json", **head):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": len(body), **{k.replace("_", "-"): v for k, v in head.items()}}.items():
            self.send_header(k, str(v))
        self.end_headers()
        with contextlib.suppress(OSError):
            self.wfile.write(body)

    def do_GET(self):
        voice = {"type": "enum", "values": ["ann", "bob"]}
        both = [dict(id="lab/timed", formats=["mp3", "pcm"], times=["word"], price="0.00001"), dict(id="lab/plain", formats=["mp3", "pcm"], times=[], price="0.00002"),
                dict(id="lab/short", formats=["wav"], times=[], price="0")]
        if self.path.startswith("/v1/models?"):
            self.send(200, {"data": [dict(id=m["id"], supported_voices=voice["values"], pricing=dict(prompt=m["price"], completion="0")) for m in both]})
        elif self.path == "/v1/audio/speech/models":
            self.send(200, {"data": [dict(id=m["id"], input_modalities=[{"type": "text", **({"max_characters": 120} if m["id"] == "lab/short" else {})}],
                                          output_modalities=[dict(type="speech", supported_parameters=dict(voice=voice, response_format=dict(type="enum", values=m["formats"]),
                                                                  timestamp_granularities=dict(type="enum", values=m["times"])))]) for m in both]})
        elif self.path == "/v1/models":
            self.send(200, {"data": [{"id": "tiny"}, {"id": "big"}]})
        elif self.path == "/v1/audio/voices":
            self.send(200, {"voices": ["ann", "bob"]})
        else:
            self.send(404, b"nothing here", "text/plain")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with self.lock:
            self.asked.append(body), self.seen_with.append(dict(self.headers))
            todo = self.plan.pop(0) if self.plan else None
        error = lambda code, said, **h: self.send(code, {"error": {"code": code, "message": said}}, **h)
        if isinstance(todo, tuple):
            return error(todo[0], todo[1], **(todo[2] if len(todo) > 2 else {}))
        if todo == "html":
            return self.send(200, b"<html>Welcome to the wifi</html>", "text/html")
        if todo == "silence":
            return self.send(200, wav_bytes(np.zeros(24000)), "audio/wav")
        if todo == "error inside 200":
            return self.send(200, {"error": {"code": 502, "message": "upstream went away"}})
        if todo == "cut off":
            self.send_response(200), self.send_header("Content-Type", "audio/wav"), self.send_header("Content-Length", "99999"), self.end_headers()
            self.wfile.write(b"RIFF")
            return self.connection.close()
        if body.get("voice") not in ("ann", "bob"):
            return error(400, "Unknown voice")
        x, words, _ = tones(body["input"])
        pcm = (x * 32767).astype("<i2").tobytes()
        if body.get("timestamp_granularities"):
            return self.send(200, dict(audio=base64.b64encode(pcm).decode(), media_type="audio/pcm;rate=24000", words=[dict(text=w, start=a, end=b) for w, a, b in words]))
        if body["response_format"] == "pcm":
            return self.send(200, pcm, "audio/pcm;rate=24000;channels=1")
        self.send(200, wav_bytes(x), "audio/wav")


server = type("Server", (NoLookup, ThreadingHTTPServer), {})(("127.0.0.1", 0), Service)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_address[1]}/v1"
service.OPENROUTER = URL


def clean(fn):
    """Each test starts with no choice, no key, no recordings, and an ear that knows the stand-in's tones."""
    def run():
        shutil.rmtree(HOME, ignore_errors=True)
        os.makedirs(HOME)
        V.CACHE_DIR = os.path.join(HOME, "cache", "voice")
        Service.asked, Service.plan, Service.seen_with, voices._now = [], [], [], None
        voices._open.clear()
        voices.use("")
        voices.save_key("openrouter", KEY)
        real, wait = ltk.align.align, service.random.uniform
        ltk.align.align = lambda wav, text, wide=False: (tones(text)[2], 0.0)
        service.random.uniform = lambda a, b: 0
        try:
            fn()
        finally:
            ltk.align.align, service.random.uniform = real, wait
    run.__name__ = fn.__name__
    return run


def run(*args):
    """`ltk ...`: (exit code, what it printed)"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(args))
    assert KEY not in out.getvalue()
    return code, out.getvalue()


def fails(fn, *has):
    try:
        fn()
    except voices.NoVoice as e:
        assert all(h in str(e) for h in has) and KEY not in str(e), e
        return str(e)
    raise AssertionError("no error")


@clean
def test_which_voice():
    """The environment, then the video, then the saved choice, then the built-in voice."""
    assert voices.get().name.endswith("/Zoey")
    voices.save("mine", {"kind": "command", "command": ["x"], "natural": 1.0}, use=True)
    assert voices.get().name == "mine"
    voices.use("phonon-13m/Hugh")
    assert voices.get().name == "phonon-13m/Hugh"
    os.environ["LTK_VOICE_NAME"] = "phonon-31m/miles"
    try:
        assert voices.get().name == "phonon-31m/Miles" and voices.get().repo.endswith("31m-en")
    finally:
        del os.environ["LTK_VOICE_NAME"]
    voices.use("")
    voices.save("", None, use=True)
    assert voices.get().kind == "phonon" and "mine" in voices.saved()
    fails(lambda: voices.get("Hugo"), "Hugh", "ltk voices")
    fails(lambda: voices.get("phonon-31m/Nobody"), "Zoey")
    with open(os.path.join(voices.folder(), "voices.json"), "w", encoding="utf-8") as f:
        f.write("{oops")
    fails(voices.get, "voices.json", "delete it")


@clean
def test_two_choices_at_the_same_moment():
    """Windows gives files written within 16 ms the same time."""
    path = os.path.join(voices.folder(), "voices.json")
    for name in ("one", "two"):
        voices.save(name, {"kind": "server", "url": f"http://127.0.0.1:1/{name}"}, use=True)
        os.utime(path, (1e9, 1e9))
        assert voices.get().name == name


@clean
def test_the_first_model_stays():
    """With nothing chosen, a new computer gets the 31M model, which needs no account; one that has the 13M keeps it, also after trying the 31M."""
    assert voices.get().name == "phonon-31m/Zoey" and voices.get("Hugh").name == "phonon-31m/Hugh"
    for age, (model, now) in enumerate((("phonon-13m", "phonon-13m"), ("phonon-31m", "phonon-13m"))):
        folder = os.path.join(voices.CACHE, model)
        os.makedirs(folder)
        with open(os.path.join(folder, ".complete"), "w"):
            pass
        os.utime(os.path.join(folder, ".complete"), (1e9 + age, 1e9 + age))
        voices._now = None
        voices._open.clear()
        assert voices.get().name == now + "/Zoey" and voices.get("Hugh").name == now + "/Hugh", voices.get().name


@clean
def test_old_recordings_stay():
    """The keys of Phonon 13M's clips, as LTK 1.0 made them."""
    assert V._key("Euler says 2x.", "phonon-13m/Zoey", 1.0) == "4415b2a6b94e71c88bc94bf5"
    assert V._key("Now flip the list. [pause 0.8] So 2x is even, right?", "phonon-13m/Hugh", 1.15) == "87a34ebe087be91e37ebc734"
    assert V._key("a", "phonon-31m/Zoey", 1.0) != V._key("a", "phonon-13m/Zoey", 1.0)


@clean
def test_what_others_read():
    """Maths is read for every voice, but only Phonon needs Euler spelled out; the aligner always gets the word as it sounds."""
    text = "Euler's e^{iπ} = -1: a matrix A, 3.1415 of 10,000 in O(N log N), iff NumPy knows Poincaré"
    toks = V._tokens(text)
    assert V._script(toks, False)[0] == ("Euler's e to the i pi equals minus one, a matrix A, three point one four one five of ten thousand in O of N log N, "
                                         "if and only if num-pie knows Poincaré.")
    assert "oiler's ee to the eye pie" in V._script(toks)[0].replace(" pi ", " pie ")
    heard = []
    ltk.align.align = lambda wav, t, wide=False: (heard.append(t), (tones(t)[2], 0.0))[1]
    voices.save("s", {"kind": "server", "url": URL, "model": "tiny", "voice": "ann", "natural": 1.0, "format": "wav"}, use=True)
    clip = V.synth("Euler knew x.")
    assert Service.asked[-1]["input"] == "Euler knew x." and heard[-1] == "oiler knew ex." and [w.text for w in clip.words] == ["Euler", "knew", "x"]


@clean
def test_openrouter():
    code, out = run("voices", "use", "openrouter/lab/timed/ANN")
    assert code == 0 and "from the voice itself" in out and "$0.05" in out, out
    v = voices.get()
    assert v.name == "openrouter/lab/timed/ann" and v.paid and v.entry["times"] == "own" and v.entry["format"] == "pcm", v.entry
    for head in Service.seen_with:              # nothing that says who, where or for what
        assert set(k.lower() for k in head) <= {"accept", "accept-encoding", "authorization", "connection", "content-length", "content-type", "host", "user-agent"}, head
        assert head["Authorization"] == "Bearer " + KEY and head["User-Agent"] == "python"
    assert all(set(b) <= {"model", "voice", "input", "response_format", "timestamp_granularities"} for b in Service.asked)
    for folder, _, names in os.walk(HOME):      # the key is in its own file and nowhere else
        for n in names:
            with open(os.path.join(folder, n), "rb") as f:
                assert (KEY.encode() in f.read()) == (n == "keys.json"), n
    if os.name == "posix":
        assert os.stat(os.path.join(voices.folder(), "keys.json")).st_mode & 0o77 == 0
    n = len(Service.asked)
    clip = V.synth(LINE)
    spoken = tones("Take the list, and flip it around.")[1]
    assert len(Service.asked) == n + 1 and [w.text for w in clip.words] == ["Take", "the", "list", "and", "flip", "it", "around"]
    k = V.RATE * v.natural
    assert abs((clip.words[2].start - clip.words[0].start) - (spoken[2][1] - spoken[0][1]) / k) < 0.03
    os.remove(clip.path)
    V.synth(LINE), V.synth(LINE, speed=1.2)     # the same words at another speed, or their clip deleted: no second payment
    assert len(Service.asked) == n + 1
    assert V.bill([LINE]) == (0, 0) and V.bill(["Hello there."])[0] == 12 and abs(V.bill(["Hello there."])[1] - 0.00012) < 1e-9


@clean
def test_wrong_names_cost_nothing():
    fails(lambda: menu.main(cli_args("use", "openrouter/lab/timid/ann")), "lab/timed", "ltk voices openrouter")
    fails(lambda: menu.main(cli_args("use", "openrouter/lab/timed/anne")), "ann", "ltk voices openrouter lab/timed")
    fails(lambda: menu.main(cli_args("use", "openrouter/lab/timed")), "Choose one of the voices")
    fails(lambda: menu.main(cli_args("use", "openrouter/lab")), "openrouter/hexgrad/kokoro-82m/af_heart")
    voices.save_key("openrouter", "")
    fails(lambda: menu.main(cli_args("use", "openrouter/lab/timed/ann")), "https://openrouter.ai/settings/keys", "ltk voices key openrouter")
    fails(lambda: menu.main(cli_args("key", KEY)), "not in the command")
    assert not Service.asked


def cli_args(*names, **more):
    a = dict(names=list(names), model="", voice="", name="", python="", command=None, paid=None, zdr=False, quiet=True)
    return type("Args", (), {**a, **more})


def plain(**more):
    """The stand-in as a paid server that sends wav files, already tested."""
    voices.save("s", {"kind": "server", "url": URL, "model": "tiny", "voice": "ann", "natural": 1.0, "format": "wav", "paid": True, "price": [1e-5, 0], **more}, use=True)
    voices.save_key(URL, KEY)
    return voices.get()


@clean
def test_what_passes_is_waited_for():
    plain()
    Service.plan = [(429, "slow down", {"Retry_After": "1"}), (503, "busy", {"Retry_After": "0"}), "cut off", "error inside 200"]
    t = time.time()
    V.synth(LINE)
    assert len(Service.asked) == 5 and time.time() - t > 1
    Service.asked, Service.plan = [], ["cut off"] * 9            # it may have been paid for: once more, and no further
    fails(lambda: V.synth("A lost line."), "Nothing answers")
    assert len(Service.asked) == 2
    Service.asked, Service.plan = [], ["html", None]             # a take without sound: asked for again
    V.synth("Another line.")
    assert len(Service.asked) == 2


@clean
def test_what_doesn_t_pass():
    v = plain()
    for wrong, *has in (((401, f"bad key {KEY}"), "doesn't accept the key", "ltk voices key"), ((402, "no credit"), "credit", "Add credit", "same command again"),
                        ((404, "no such model"), "/v1", "model"), ((400, "too odd"), "too odd", "ltk voices test"), ((429, "daily limit", {"Retry_After": "9000"}), "fewer requests", "daily limit")):
        Service.asked, Service.plan = [], [wrong]
        fails(lambda: V.synth(LINE), *has)
        assert len(Service.asked) == 1, wrong               # no use in asking again
    Service.asked, Service.plan = [], ["silence"] * 9
    fails(lambda: V.synth(LINE), "silence", "ltk voices test")
    assert len(Service.asked) == v.takes == 2
    voices.save("gone", {"kind": "server", "url": "http://127.0.0.1:9/v1", "natural": 1.0, "format": "wav"}, use=True)
    fails(lambda: V.synth(LINE), "Nothing answers at http://127.0.0.1:9/v1", "Start the server")
    voices.save("open", {"kind": "server", "url": "http://example.com/v1", "natural": 1.0, "format": "wav"}, use=True)
    voices.save_key("http://example.com/v1", KEY)
    fails(lambda: V.synth(LINE), "isn't encrypted")


@clean
def test_an_interrupted_run_goes_on():
    plain().at_once = 1
    lines = [f"This is line number {w}." for w in ("one", "two", "three", "four", "five", "six")]
    Service.plan = [None, None, None, (402, "no credit")]
    fails(lambda: V.synth_many(lines), "credit")
    assert len(Service.asked) == 4 and [bool(V.cached(x)) for x in lines] == [True] * 3 + [False] * 3
    clips = V.synth_many([*lines, lines[0]])
    assert len(Service.asked) == 7 and all(clips) and clips[0] == clips[-1]


@clean
def test_several_at_once():
    voices.save_key(URL, KEY)
    v = plain()
    v.at_once = 4
    Service.plan = [(500, "oops")] * 2
    lines = [f"Line {w} is short." for w in "alpha beta gamma delta epsilon zeta eta theta".split()]
    done = []
    clips = V.synth_many([*lines, *lines], progress=lambda i, n, c: done.append((i, n)))
    assert len(clips) == 16 and done == [(i + 1, 16) for i in range(16)] and len(Service.asked) == 10 and len({b["input"] for b in Service.asked}) == 8


VIDEO = '''from ltk import *
%s
@scene
def one(s):
    d = Dot()
    s.say("Take the list, and flip it around.", FadeIn(d))
    s.say("Every pair of numbers swaps places.", d.animate.shift(RIGHT))
'''


@clean
def test_check_never_pays():
    plain()
    path = os.path.join(HOME, "clip.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(VIDEO % "")
    ran, cli._python = [], lambda code, v: ran.append(code) or type("P", (), {"pid": 0})
    real = cli._python
    try:
        for _ in range(2):
            code, out = run("check", path, "--no-board")
            assert code == 0 and "ltk voice clip.py" in out and "69 letters" in out and "under 1 cent" in out, out
        assert not ran and not Service.asked
        code, out = run("voice", path)
        assert code == 0 and "69 letters go to s, under 1 cent" in out and len(Service.asked) == 2, out
        assert "ltk voice" not in run("check", path, "--no-board")[1] and len(Service.asked) == 2
        voices.save("free", {"kind": "server", "url": URL, "model": "tiny", "voice": "bob", "natural": 1.0, "format": "wav", "paid": False}, use=True)
        assert "in the background" in run("check", path, "--no-board")[1] and ran
        with open(path, "w", encoding="utf-8") as f:
            f.write(VIDEO % 'voice.use("s")')           # this video keeps its own voice
        assert run("check", path, "--no-board")[0] == 0 and voices.get().name == "s" and not Service.asked[2:]
    finally:
        cli._python = real


@clean
def test_server():
    fails(lambda: menu.main(cli_args("use", URL)), "models there: tiny, big", "voices there: ann, bob")
    code, out = run("voices", "use", URL, "--model", "tiny", "--voice", "bob", "--name", "home")
    v = voices.get()
    assert code == 0 and v.name == "home" and not v.paid and v.entry["format"] == "wav" and Service.asked[-1]["voice"] == "bob", out
    assert "found by LTK" in out and "Authorization" not in Service.seen_with[-1]
    voices.save("far", {"kind": "server", "url": "https://voices.example/v1"})
    for far in ("https://voices.example/v1", "http://mac.local:8880/v1", "http://127.0.0.1.example.com/v1"):
        assert voices.find(far)[1]["paid"] and not voices.find(far, paid=False)[1]["paid"]          # somebody else's computer: ask first
    voices.save("near", {"kind": "server", "url": "http://mac.local:8880/v1", "natural": 1.0, "format": "wav"}, use=True)
    voices.save_key("http://mac.local:8880/v1", KEY)
    fails(lambda: V.synth(LINE), "isn't encrypted")


MINE = '''import sys
import numpy as np
print("a voice file may print")
PAID = %s

def speak(text):
    sys.path.insert(0, %r)
    from test_voices import tones
    x, words, _ = tones(text)
    return %s
'''


def write(name, text):
    path = os.path.join(HOME, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


@clean
def test_python_file():
    for n, (returns, own_times) in enumerate({"x, 24000": False, "x.tolist(), 24000": False, "np.stack([x, x]), 24000": False, "(x * 32767).astype(np.int16), 24000, words": True}.items()):
        path = write(f"mine{n}.py", MINE % ("False", HERE, returns))
        code, out = run("voices", "use", path)
        assert code == 0 and voices.get().name == f"mine{n}" and not voices.get().paid, out
        assert ("from the voice itself" in out) == own_times, out
        assert [w.text for w in V.synth(LINE).words] == ["Take", "the", "list", "and", "flip", "it", "around"]
        V.unload()
    id_ = voices.get().identity()
    voices._open.clear()
    voices._now = None
    write("mine3.py", "# a comment\n" + MINE % ("False", HERE, "(x * 32767).astype(np.int16), 24000, words"))
    assert voices.get().identity() == id_
    voices._open.clear()
    voices._now = None
    write("mine3.py", MINE % ("False", HERE, "x, 24000, words"))
    assert voices.get().identity() != id_                       # another sound: recorded again
    assert voices.find(write("dear.py", MINE % ("True", HERE, "x, 24000")))[1]["paid"]
    for code, *has in (("def speak(text):\n    return 1 / 0\n", "ZeroDivisionError", "bad.py", "line 2"), ("def speak(text):\n    return 5\n", "(samples, rate)"),
                       ("def speak(text):\n    return 'nothing.wav'\n", "nothing.wav", "no such file"), ("import os\ndef speak(text):\n    os._exit(3)\n", "stopped while it was speaking")):
        path = write("bad.py", code)
        fails(lambda: menu.main(cli_args("use", path)), *has)
    fails(lambda: menu.main(cli_args("use", write("bad.py", "x = 1\n"))), "speak(text)")
    fails(lambda: menu.main(cli_args("use", os.path.join(HOME, "none.py"))), "There's no file")
    assert voices.get().name == "mine3"                         # a voice that fails its test isn't chosen


@clean
def test_command():
    prog = write("prog.py", f"""import sys
sys.path.insert(0, {HERE!r})
from test_voices import tones, wav_bytes
text = sys.argv[2] if len(sys.argv) > 2 else sys.stdin.buffer.read().decode("utf-8").strip()
open({os.path.join(HOME, 'got.txt')!r}, "a", encoding="utf-8").write(text + chr(10))
data = wav_bytes(tones(text)[0])
sys.stdout.buffer.write(data) if sys.argv[1] == "-" else open(sys.argv[1], "wb").write(data)
""")
    for args in ((sys.executable, prog, "{out}", "{text}"), (sys.executable, prog, "{out}"), (sys.executable, prog, "-")):
        code, out = run("voices", "use", "--name", "prog", "--command", *args)
        assert code == 0 and voices.get().entry["command"] == list(args) and "found by LTK" in out, out
    v = voices.make("prog", {"kind": "command", "command": [sys.executable, prog, "{out}", "{text}"]})
    odd = 'Say $(touch pwned) `touch pwned`; touch pwned & "x" {out} %PATH% \\ é.'
    v.speak(odd, 1)
    with open(os.path.join(HOME, "got.txt"), encoding="utf-8") as f:
        assert f.read().splitlines()[-1] == odd                 # one argument, as it is: no shell read it
    v.speak("-o evil is no option.", 1)
    with open(os.path.join(HOME, "got.txt"), encoding="utf-8") as f:
        assert f.read().splitlines()[-1] == " -o evil is no option."
    assert not os.path.exists("pwned")
    fails(lambda: menu.main(cli_args("use", command=["no-such-program", "{out}"])), "There's no program 'no-such-program'")
    fails(lambda: menu.main(cli_args("use", command=[sys.executable, "-c", "import sys; sys.exit('out of paint')", "{out}"])), "out of paint")
    fails(lambda: menu.main(cli_args("use", command=[sys.executable, "-c", "pass", "{out}"])), "wrote nothing")
    real, own.Command._program = own.Command._program, lambda self: "C:\\voice.BAT"
    try:
        fails(lambda: v.speak("Hello.", 1), "batch file", "standard input")
    finally:
        own.Command._program = real


@clean
def test_say():
    if not shutil.which("say"):
        return print("skipped: this system has no `say`")
    ltk.align.align = REAL
    code, out = run("voices", "use", "--name", "samantha", "--command", "say", "-v", "Samantha", "--data-format=LEI16@22050", "-o", "{out}", "{text}")
    assert code == 0 and "found by LTK" in out, out
    ws = V.synth("Now flip the list. [pause 0.8] So 2x is even, right?").words
    assert [w.text for w in ws] == "Now flip the list So 2x is even right".split() and all(a.end <= b.start + 1e-6 for a, b in zip(ws, ws[1:]))


REAL = ltk.align.align


@clean
def test_shorter_pieces_when_unsure():
    """A line whose words LTK can't find is asked for again sentence by sentence; a paid one no more than twice."""
    plain()
    ltk.align.align = lambda wav, t, wide=False: (tones(t)[2], 9.0 if len(t) > 40 else 0.0)
    V.synth("The first half is here. And the second half is there.")
    assert [b["input"] for b in Service.asked] == ["The first half is here. And the second half is there.", "The first half is here.", "And the second half is there."]
    ltk.align.align = lambda wav, t, wide=False: (tones(t)[2], 9.0)
    Service.asked = []
    with warnings.catch_warnings(record=True) as got:
        warnings.simplefilter("always")
        V.synth("One line only, as it is.")
    assert len(Service.asked) == 2 and "Listen to it" in str(got[0].message)          # never more than twice


@clean
def test_own_word_times():
    text = "Twenty one, don't stop."
    s, own_ = V._script(V._tokens(text), False)
    got = V._own(s, own_, [("Twenty-one,", 0.1, 0.9), ("don’t", 1.0, 1.4), ("stop.", 1.5, 2.0)])
    assert [round(a, 2) for a, _ in got.values()] == [0.1, 0.63, 1.0, 1.5], got
    assert V._own(s, own_, [("something", 0, 1), ("else", 1, 2)]) is None


@clean
def test_sound_files():
    x = tones(LINE)[0]
    for rate in (8000, 22050, 24000, 44100):
        y = np.interp(np.arange(0, len(x) / V.SR, 1 / rate), np.arange(len(x)) / V.SR, x)
        for got in (voices.sound(wav_bytes(y, rate)), voices.sound((y * 32767).astype("<i2").tobytes(), rate)):
            assert abs(len(got) - len(x)) < 200 and abs(np.abs(got).max() - 0.3) < 0.02, (rate, len(got), len(x))
    streamed = bytearray(wav_bytes(x))
    streamed[4:8] = streamed[40:44] = b"\xff\xff\xff\xff"           # a server that didn't know the length yet
    assert abs(len(voices.sound(bytes(streamed))) - len(x)) < 200
    for junk in (b"", b"not a sound", os.urandom(3000), wav_bytes(np.zeros(24000))):
        try:
            voices.sound(junk)
            raise AssertionError("took junk for sound")
        except voices.BadSound:
            pass


@clean
def test_setup_never_fails():
    """What the installers call, on a computer that can't reach the voice."""
    from ltk.voices import phonon
    real, phonon.Phonon._files = phonon.Phonon._files, lambda self: (_ for _ in ()).throw(voices.NoVoice("Check the connection, then: ltk voices setup"))
    try:
        code, out = run("voices", "setup", "--quiet")
    finally:
        phonon.Phonon._files = real
    assert code == 0 and "ltk voices setup" in out and voices.get().name == "phonon-31m/Zoey", out


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and (not sys.argv[1:] or name in sys.argv[1:]):
            fn()
            print("ok", name, flush=True)
    shutil.rmtree(HOME, ignore_errors=True)
