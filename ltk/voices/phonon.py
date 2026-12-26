"""Phonon, the voice that comes with LTK: two small models by Gradium that run on this computer's processor."""
from __future__ import annotations

import os
import sys

from . import CACHE, Engine, NoVoice

# natural, cost: see Engine. They aren't part of the cache keys, so a change of `natural` needs a new voice.VERSION.
MODELS = {
    "phonon-13m": dict(repo="gradium/phonon-13.3m-en", revision="fb260bbbc18775db0b85c2b736fa03b855787e84", megabytes=50, login=True,
                       licence="CC BY-NC 4.0: no commercial use", natural=1.0, cost=0.1),
    "phonon-31m": dict(repo="gradium/phonon-31m-en", revision="a924866d9e6e2ad91fc3c797d3ef28587f021026", megabytes=115, login=False,
                       licence="Apache 2.0: any use", natural=0.95, cost=0.2),
}
CATALOG, CATALOG_REVISION = "gradium/phonon-voices", "6eb682034a8b7ddf8b0cc14664975b93f1bcb403"
WHO = {
    "American women": "Zoey, Juniper, Everly, Harper, Hadley, Delia, Marlowe, Brooklyn",
    "American men": "Easton, Micah, Trevor, Russell, Preston, Miles, Sterling",
    "British women": "Maeve, Freya, Pippa, Elodie-Rose, Imogen, Lottie, Bryony, Tilly",
    "British men": "Alfie, Hugh, Edwin, Spencer, Toby, Teddy, Reuben",
    "characters": "Captain Silas Blackwater, Morwenna of the Deep, Old Mortlake, Azgorath, Fennick the Young Elf, The Thing Under the Stairs, "
                  "Vyrmathrax the Ancient, Grub the Ogre, Master Aldric, The Snow Queen, Sir Bramwell, Fairy Godmother",
}
NAMES = [n for names in WHO.values() for n in names.split(", ")]
SLOW = 0.5              # the models' own setting for longer words: they talk fast (230 words a minute; this makes it 210)


def _folder(model):
    return os.path.join(CACHE, model)


def here(model) -> bool:
    return os.path.exists(os.path.join(_folder(model), ".complete"))


def login_steps(model):
    m = MODELS[model]
    return f"""The voice {model} isn't on this computer yet, and its download needs a login. Once per computer:
  1. Accept its terms:       https://huggingface.co/{m['repo']}
  2. Create a read token:    https://huggingface.co/settings/tokens
  3. Give the token to LTK:  ltk voices key huggingface
Or take the voice that needs none of this: ltk voices use phonon-31m/Zoey
Until then timing is estimated, and `ltk render --draft` works."""


class Phonon(Engine):
    kind, respell, limit, hard, takes = "phonon", True, 170, 300, 8    # made for about 50 of its tokens at a time: 170 letters

    def __init__(self, name, entry):
        super().__init__(name, entry)
        self.model, self.voice, self.tts = entry["model"], entry["voice"], None
        self.is_ = MODELS[self.model]
        self.repo = self.is_["repo"]

    natural = property(lambda self: self.is_["natural"])
    cost = property(lambda self: self.is_["cost"])
    about = property(lambda self: f"{self.voice} ({self.model})")

    @classmethod
    def read(cls, name, **options):
        model, _, voice = name.rpartition("/")
        if options or model not in ("", *MODELS):
            return None
        if voice.lower() in MODELS:                 # the model alone
            model, voice = voice.lower(), "Zoey"
        voice = next((n for n in NAMES if n.lower() == voice.lower()), "")
        if not voice:
            if model:
                raise NoVoice(f"{model} has no voice {name.rpartition('/')[2]!r}. There are: {', '.join(NAMES)}")
            return None
        model = model or cls.standard().split("/")[0]
        return f"{model}/{voice}", {"model": model, "voice": voice}

    @staticmethod
    def standard() -> str:
        """The voice when nothing is chosen: Zoey, with the model that was installed first; on a new computer, the one that needs no login."""
        had = [(os.path.getmtime(os.path.join(_folder(m), ".complete")), m) for m in MODELS if here(m)]
        return f"{min(had)[1] if had else 'phonon-31m'}/Zoey"

    def problem(self):
        if here(self.model) or not self.is_["login"]:
            return ""
        from huggingface_hub import get_token
        return "" if get_token() else login_steps(self.model)

    def _files(self):
        """The folder of the model and the one of the voices, which the models share; downloaded once."""
        folder = _folder(self.model)
        place = next((p for m in (self.model, *MODELS) if here(m) and os.path.exists(os.path.join(p := os.path.join(_folder(m), "catalog"), "voices.jsonl"))), "")
        if here(self.model) and place:
            return folder, place
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import HfHubHTTPError, LocalEntryNotFoundError
        from huggingface_hub.utils import logging
        logging.set_verbosity_error()                   # it would tell people to log in, for a voice that needs no login
        token = None if self.is_["login"] else False    # what needs no login doesn't get to see the user's
        if self.problem():
            raise NoVoice(self.problem())
        print(f"ltk: downloading the narration voice once ({self.is_['megabytes']} MB, to {folder})", file=sys.stderr, flush=True)
        try:
            snapshot_download(self.repo, revision=self.is_["revision"], local_dir=folder, token=token,
                              allow_patterns=["config.json", "tokenizer.json", "model.safetensors", "default-voice.safetensors", "README.md", "LICENSE"])
            if not place:
                place = os.path.join(folder, "catalog")
                snapshot_download(CATALOG, revision=CATALOG_REVISION, local_dir=place, allow_patterns=["voices.jsonl"], token=token)
                snapshot_download(CATALOG, revision=CATALOG_REVISION, local_dir=place, allow_patterns=[v["filename"] for v in _voices(place)], token=token)
        except HfHubHTTPError as e:
            if self.is_["login"] and e.response is not None and e.response.status_code in (401, 403):
                raise NoVoice(login_steps(self.model)) from None
            raise NoVoice(f"huggingface.co would not send the voice {self.model} ({e.response.status_code if e.response is not None else 'no answer'}). "
                          "Try again later: ltk voices setup") from None
        except (LocalEntryNotFoundError, OSError) as e:
            raise NoVoice(f"The voice {self.model} could not be downloaded ({type(e).__name__}). Check the connection, then: ltk voices setup") from None
        open(os.path.join(folder, ".complete"), "w").close()
        return folder, place

    def speak(self, text, take):
        """The first take whose words come out right is used, and take n is always the same sound: a line never changes by itself."""
        if self.tts is None:
            folder, place = self._files()
            import ptts
            ptts.set_num_threads(int(os.environ.get("LTK_VOICE_THREADS", 2)))
            self.tts = ptts.TTS(folder, lang="none", device="cpu", quant="f32", voice_catalog=place)     # all local
            self.tts.set_conditions({"duration_delta": SLOW})
        return self.tts.synth(text, voice=self.voice, seed=take), None

    def close(self):
        self.tts = None


def _voices(place):
    import json
    with open(os.path.join(place, "voices.jsonl"), encoding="utf-8") as f:
        return [v for v in map(json.loads, f) if v["language"] == "en"]
