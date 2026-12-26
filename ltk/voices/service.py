"""Voices behind the OpenAI speech API, `POST .../audio/speech`: OpenRouter, and any other server that speaks it, such as one on this computer.

The narration text goes to the service, and nothing else: no name, no file, no title. The key goes only to the host it was given for."""
from __future__ import annotations

import base64
import difflib
import http.client
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from email.message import Message
from urllib.parse import quote, urlsplit

from . import CACHE, SR, BadSound, Engine, NoVoice, key, sound

OPENROUTER = "https://openrouter.ai/api/v1"
TRIES, PATIENCE = 6, 65             # requests for one piece of text; the longest wait the service may ask for, in seconds
BUSY = {408, 429, 500, 502, 503, 504, 524, 529}
MOST = 100 << 20                    # bytes of one answer
RATES = {"heygen/": 44100}          # models that send raw samples, and don't say at what rate


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):  # it would take the key and the text along to another host
        return None


_opener = urllib.request.build_opener(_Stay)


def _fetch(url, body=None, secret="", timeout=30):
    """(bytes, headers)"""
    h = {"User-Agent": "python", "Accept": "*/*"}
    if body is not None:
        h["Content-Type"] = "application/json"
    if secret:
        h["Authorization"] = f"Bearer {secret}"
    r = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), h)
    with _opener.open(r, timeout=timeout) as f:
        data = f.read(MOST + 1)
        if len(data) > MOST:
            raise BadSound("an answer of over 100 MB")
        whole = f.headers.get("Content-Length") or ""
        if whole.isdigit() and len(data) < int(whole):
            raise http.client.IncompleteRead(data, int(whole) - len(data))      # read() says nothing about it when it's given a size
        return data, f.headers


def _reason(data) -> tuple:
    """(code, message) of an error the service describes in JSON, else (0, "")."""
    try:
        e = json.loads(data).get("error")
        e = e if isinstance(e, dict) else {"message": e} if e else {}
        code = e.get("code")
        return code if isinstance(code, int) else 0, re.sub(r"\s+", " ", str(e.get("message") or ""))[:300]
    except (ValueError, AttributeError):
        return 0, ""


def _local(url) -> bool:
    """Is that this computer? Only then may a key travel unencrypted, and only then is a server free unless the user says so."""
    host = urlsplit(url).hostname or ""
    return host in ("localhost", "::1") or bool(re.fullmatch(r"127\.\d+\.\d+\.\d+", host))


class Server(Engine):
    kind, parts = "server", ("url", "model", "voice")

    def __init__(self, name, entry):
        super().__init__(name, entry)
        self.url = entry["url"].rstrip("/")
        self.host = urlsplit(self.url).netloc
        self.place = self.url
        self.at_once = 1 if _local(self.url) else 4
        most = entry.get("max") or 10 ** 6
        self.limit, self.hard = min(300, int(most * 0.8)), min(400, most)
        self.hold = 0.0                             # no request before this time

    paid = property(lambda self: bool(self.entry.get("paid")))
    takes = property(lambda self: 2 if self.paid else 3)

    @classmethod
    def read(cls, name, model="", voice="", paid=None, called="", **other):
        if not re.match(r"https?://", name):
            return None
        url = re.sub(r"/audio/speech/?$", "", name).rstrip("/")
        entry = {"url": url, "model": model, "voice": voice, "paid": not _local(url) if paid is None else paid}
        return called or "/".join(x for x in (urlsplit(url).netloc, model, voice) if x), entry

    # ---- asking

    def _fail(self, code, said) -> NoVoice:
        if code in (300, 301, 302, 303, 307, 308):
            return NoVoice(f"{self.url} sends requests on to another address{': ' + said if said else ''}. If you trust that one, use it: ltk voices use https://...")
        said = f" It said: {said}{'' if said[-1] in '.!?' else '.'}" if said else ""
        at = f"{self.host} answered with an error ({code})."
        if code in (401, 403) and not key(self.place):
            return NoVoice(f"{self.host} wants a key. Give it to LTK with: ltk voices key {self.place}")
        if code == 401:
            return NoVoice(f"{self.host} doesn't accept the key. Give LTK the right one with: ltk voices key {self.place}")
        if code == 402:
            return NoVoice(f"The credit at {self.host} is used up, or the key's limit is reached.{said} Add credit"
                           f"{' at https://openrouter.ai/settings/credits' if self.kind == 'openrouter' else ''}, then run the same command again.")
        if code == 404 and self.kind == "server":
            return NoVoice(f"There's no speech at {self.url}/audio/speech. Check the address (it usually ends in /v1) and the model's name.{said}")
        if code == 429:
            return NoVoice(f"{self.host} wants fewer requests.{said} Wait a few minutes, then run the same command again"
                           + (" (free models allow 20 a minute and 50 a day, or 1000 a day once you've bought 10 credits)." if self.entry.get("model", "").endswith(":free") else "."))
        if code in BUSY:
            return NoVoice(f"{self.host} is having trouble ({code}), and kept having it through {TRIES} tries.{said} Run the same command again later.")
        return NoVoice(f"{at}{said} Try the voice alone: ltk voices test {self.name}")

    def _ask(self, body):
        """The service's answer, however long it takes within reason: waits when told to, and tries again what may pass."""
        secret = key(self.place)
        if secret and self.url.startswith("http://") and not _local(self.url):
            raise NoVoice(f"{self.url} isn't encrypted, so LTK won't send your key there. Use an https:// address.")
        wait, lost = 1.0, 0
        for n in range(TRIES):
            if self.stop.wait(max(0.0, self.hold - time.time())):
                raise NoVoice("stopped")
            pause = None
            try:
                data, head = _fetch(self.url + "/audio/speech", body, secret, 120)
                code, said = _reason(data) if data[:1] == b"{" else (0, "")
                if not said:
                    return data, head
                code = code or 500
            except urllib.error.HTTPError as e:
                code, head = e.code, e.headers or Message()
                try:
                    said = _reason(e.read(100000))[1]
                except (OSError, http.client.HTTPException):
                    said = ""
                if 300 <= code < 400:
                    said = head.get("Location") or ""
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
                why, lost = getattr(e, "reason", e), lost + 1
                if lost > 1 or n == TRIES - 1:      # it may have been spoken, and paid for: only once more
                    raise NoVoice(f"Nothing answers at {self.url}. Start the server, then run the same command again." if _local(self.url) else
                                  f"Can't reach {self.host} ({type(why).__name__}). Check the connection, then run the same command again.") from None
                code, said, head = 0, "", Message()
            if secret:
                said = said.replace(secret, "(your key)")
            if code:
                again = code in BUSY or code == 402 and head.get("Retry-After")
                if not again or n == TRIES - 1 or (head.get("X-Should-Retry") or "").lower() == "false":
                    raise self._fail(code, said)
                with_time = head.get("Retry-After") or ""
                if re.fullmatch(r"\d+(\.\d+)?", with_time):
                    pause = float(with_time)
                elif re.fullmatch(r"\d{12,}", head.get("X-RateLimit-Reset") or ""):
                    pause = max(0.0, int(head["X-RateLimit-Reset"]) / 1000 - time.time())
                if (pause or 0) > PATIENCE:
                    raise self._fail(code, said)
            pause = (wait if pause is None else pause) + random.uniform(0, wait / 2)
            if code == 429:
                self.hold = max(self.hold, time.time() + pause)     # for all requests, not just this one
            elif self.stop.wait(pause):
                raise NoVoice("stopped")
            wait = min(2 * wait, 30)

    def _body(self, text):
        e = self.entry
        body = {"input": text, "response_format": e.get("format") or "wav"}
        body.update({k: e[k] for k in ("model", "voice") if e.get(k)})
        if e.get("timed"):
            body["timestamp_granularities"] = ["word"]
        if e.get("zdr"):
            body["provider"] = {"zdr": True}
        return body

    def speak(self, text, take):
        data, head = self._ask(self._body(text))
        kind, words = (head.get("Content-Type") or "").lower(), None
        if data[:1] == b"{":                        # sound with its word times (or raw samples that happen to start with that byte)
            try:
                d = json.loads(data)
                data, kind = base64.b64decode(d["audio"]), str(d.get("media_type") or "").lower()
                words = [(str(w["text"]), float(w["start"]), float(w["end"])) for w in d.get("words") or []] or None
            except (ValueError, KeyError, TypeError):
                if "json" in kind:
                    raise BadSound("an answer that LTK can't read") from None
        if data[:4] in (b"RIFF", b"OggS", b"fLaC") or data[:3] == b"ID3":
            return sound(data), words
        if "pcm" not in kind and (self.entry.get("format") != "pcm" or "html" in kind or "json" in kind):
            if "html" in kind or data[:1] == b"<":
                raise BadSound("a web page, not sound")
            return sound(data), words
        told = Message()
        told["Content-Type"] = kind or "audio/pcm"
        rate = int(told.get_param("rate") or 0) or self.entry.get("rate") or 0
        if not rate:
            raise _NoRate("raw samples without their rate")
        return sound(data, rate, int(told.get_param("channels") or 1)), words

    def price(self, letters, seconds):
        return cost(self.entry.get("model", ""), self.entry.get("price"), letters, seconds)

    formats = ("wav", "mp3", "pcm")

    def prepare(self):
        """Find a format that this server can send."""
        if self.entry.get("format"):
            return
        last = None
        for f in self.formats:
            self.entry["format"] = f
            try:
                self.speak("Ready.", 1)
                return
            except _NoRate:
                self.entry["rate"] = SR             # what the API's own documentation says raw samples have
                return
            except (BadSound, NoVoice) as e:
                last = last or e
                if isinstance(e, NoVoice) and "(400)" not in str(e) and "(422)" not in str(e) and "(500)" not in str(e):
                    break
        self.entry.pop("format", None)
        raise last


class _NoRate(BadSound):
    pass


class OpenRouter(Server):
    kind, parts = "openrouter", ("model", "voice")

    def __init__(self, name, entry):
        super().__init__(name, {**entry, "url": OPENROUTER})
        self.entry = entry                          # the address isn't part of it
        self.place = "openrouter"

    paid = True                                     # free models too: their requests are counted

    @classmethod
    def read(cls, name, model="", voice="", zdr=None, called="", **other):
        if name.split("/")[0].lower() != "openrouter":
            return None
        parts = name.split("/")[1:]
        model, voice = model or "/".join(parts[:2]), voice or "/".join(parts[2:])
        if model.count("/") != 1:
            raise NoVoice("Name a model and a voice, like openrouter/hexgrad/kokoro-82m/af_heart. The models and their prices: ltk voices openrouter")
        return called or f"openrouter/{model}/{voice}".rstrip("/"), {"model": model, "voice": voice, **({"zdr": True} if zdr else {})}

    def problem(self):
        return "" if key("openrouter") else ("OpenRouter needs your key. Make one at https://openrouter.ai/settings/keys, then: ltk voices key openrouter\n"
                                             "(or set OPENROUTER_API_KEY)")

    def _fail(self, code, said):
        if code == 404:
            return NoVoice(f"OpenRouter has no {'provider that keeps no data ' if self.entry.get('zdr') else 'such voice model now '}"
                           f"for {self.entry['model']}. See the models: ltk voices openrouter")
        return super()._fail(code, said)

    def prepare(self):
        """Look the model up in the public list, before any money is spent."""
        e, all_ = self.entry, models(fresh=True)
        m = all_.get(e["model"])
        if not m:
            near = difflib.get_close_matches(e["model"], all_, 3, 0.4)
            raise NoVoice(f"OpenRouter has no speech model {e['model']!r}." + (f" Did you mean {' or '.join(near)}?" if near else "") + " See them: ltk voices openrouter")
        names = m["voices"]
        exact = next((n for n in names if n.lower() == e["voice"].lower()), "")
        if names and not exact:
            if len(names) > 1:
                near = difflib.get_close_matches(e["voice"], names, 5, 0.5) if e["voice"] else []
                raise NoVoice((f"{e['model']} has no voice {e['voice']!r}. " if e["voice"] else f"Choose one of the voices of {e['model']}. ")
                              + (f"Did you mean {' or '.join(near)}? " if near else "") + f"See them: ltk voices openrouter {e['model']}")
            exact = names[0]
        e["voice"] = exact or e["voice"]
        self.name = f"openrouter/{e['model']}/{e['voice']}".rstrip("/") if self.name.startswith("openrouter/") else self.name
        e.update(price=m["price"], priced=time.strftime("%Y-%m-%d"), timed=m["timed"])
        if m["max"]:
            e["max"] = m["max"]
            self.limit, self.hard = min(300, int(m["max"] * 0.8)), min(400, m["max"])
        if e.get("format"):
            return
        has = m["formats"] or ["mp3"]
        if "pcm" in has:                            # exact, if the service says at what rate
            e["format"] = "pcm"
            try:
                self.speak("Ready.", 1)
                return
            except _NoRate:
                e["rate"] = next((r for k, r in RATES.items() if e["model"].startswith(k)), SR)
        for f in ("wav", "mp3"):
            if f in has:
                e["format"] = f
                e.pop("rate", None)
                return


def cost(model, price, letters, seconds):
    """Dollars. Most models charge for each letter of the text; some for the length of the sound, in a unit that only a few of them explain."""
    if not price:
        return None
    a, b = price
    if not b:
        return a * letters
    if model.startswith("google/"):
        return a * letters / 4 + b * 25 * seconds   # tokens: about four letters, or a 25th of a second
    if model.startswith("bytedance-seed/seed-audio"):
        return a * letters + b * seconds
    return None


def models(fresh=False) -> dict:
    """OpenRouter's speech models: {id: {voices, formats, timed, max, price}}. The lists are public: no key is sent."""
    path = os.path.join(CACHE, "openrouter.json")
    try:
        if not fresh and time.time() - os.path.getmtime(path) < 86400:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    except (OSError, ValueError):
        pass
    try:
        a = json.loads(_fetch(OPENROUTER + "/models?output_modalities=speech")[0])["data"]
        b = {x["id"]: x for x in json.loads(_fetch(OPENROUTER + "/audio/speech/models")[0])["data"]}
        out = {}
        for m in a:
            out_ = next((o for o in b.get(m["id"], {}).get("output_modalities", []) if o.get("type") == "speech"), {}).get("supported_parameters", {})
            text = next((i for i in b.get(m["id"], {}).get("input_modalities", []) if i.get("type") == "text"), {})
            values = lambda k: (out_.get(k) or {}).get("values") or []
            out[m["id"]] = dict(voices=m.get("supported_voices") or values("voice"), formats=values("response_format"), timed="word" in values("timestamp_granularities"),
                                max=text.get("max_characters") or 0, price=[float(m["pricing"].get(k) or 0) for k in ("prompt", "completion")])
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
        raise NoVoice(f"Can't reach openrouter.ai ({type(getattr(e, 'reason', e)).__name__}). Check the connection and try again.") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise NoVoice("OpenRouter's list of models has changed in a way this version of LTK can't read. Update LTK, or choose another voice: ltk voices") from None
    os.makedirs(CACHE, exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(out, f)
    os.replace(path + ".tmp", path)
    return out


def ask_server(url) -> tuple:
    """(models, voices) that a server names, as far as it does."""
    got = []
    for path, keys in (("/models", ("data", "models")), ("/audio/voices", ("voices", "data"))):
        try:
            d = json.loads(_fetch(url.rstrip("/") + path, secret=key(url.rstrip("/")) if _local(url) or url.startswith("https") else "", timeout=5)[0])
            d = next((d[k] for k in keys if isinstance(d.get(k), list)), []) if isinstance(d, dict) else d
            got.append([str(x.get("id") or x.get("name") if isinstance(x, dict) else x) for x in d])
        except (OSError, ValueError, http.client.HTTPException, BadSound):
            got.append([])
    return tuple(got)
