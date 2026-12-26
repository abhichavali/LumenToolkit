# Voices

`ltk voices` shows the voice in use and the ones you can choose. Any voice gets the same treatment: LTK reads the maths for it, finds the time of
every word so that pictures land on them, and brings it to the same pace and loudness.

```
ltk voices hear Hugh        # a sample sentence, as a sound file (and aloud, if you are at a terminal)
ltk voices use Hugh         # test it, and narrate with it from now on
ltk voices test             # test the voice in use again
ltk voices use default      # back to the built-in voice
```

`use` speaks a few sentences, checks that LTK can follow the words, measures how fast the voice talks, and saves the choice. If the test fails, nothing changes.

**For one video**, put `voice.use("Hugh")` at the top of its file, after the import. **For one command**, set `LTK_VOICE_NAME=Hugh`. `LTK_VOICE=off` stops
`ltk check` from recording anything. The environment comes before the video file, and that before your saved choice.

A finished video keeps its sound and picture until you check or render it again. If the voice in use is another one by then, its narration is recorded again;
`voice.use(...)` in the file prevents that.

## Built in: Phonon

Two small models by Gradium that run on your own processor, with the same 42 voices. Nothing you write leaves the computer.

| | Download | Licence |
|---|---|---|
| `phonon-31m/Zoey` | 115 MB, no account needed | Apache 2.0: any use, also commercial |
| `phonon-13m/Zoey` | 50 MB, needs a free Hugging Face login | CC BY-NC 4.0: no commercial use |

A name alone, like `Hugh`, uses the model you already have. For the 13M model, accept its terms at https://huggingface.co/gradium/phonon-13.3m-en,
then run `ltk voices key huggingface` and `ltk voices use phonon-13m/Zoey`. Gradium asks you to tell listeners that the voice is synthetic.

## OpenRouter

One key for the speech models of many companies.

```
ltk voices openrouter                                        # models, with the price of a 6-minute video
ltk voices openrouter hexgrad/kokoro-82m                     # the voices of one model
ltk voices key openrouter                                    # paste your key (from https://openrouter.ai/settings/keys); it isn't shown
ltk voices use openrouter/hexgrad/kokoro-82m/af_heart
```

- **Your narration is sent to OpenRouter, and on to the company that runs the model.** Nothing else is: no title, no file name, nothing about you.
  `--zdr` with `use` allows only providers that promise to keep no data.
- **It costs money, so LTK records only when you ask**: `ltk voice video.py` or `ltk render video.py`. Both first say how many letters go out and about
  what they cost. `ltk check` never records with a paid voice; until then it estimates the timing. Choosing a voice sends about 350 letters.
- Every recording is kept as it arrives. The same line is never sent twice, not at another speed either, and an interrupted run goes on where it stopped. There are
  two exceptions: a line whose words come out wrong is tried once more, and so is a request that got no answer. When the service reports an error that may pass,
  such as being busy, LTK asks again up to five times.
- The key is in `keys.json` in the folder below, which only your user account can read. `OPENROUTER_API_KEY` comes before it.
- The licence is the model's own: see its page on OpenRouter.

## A speech server

Anything that answers to OpenAI's `POST /v1/audio/speech`, which most local voice servers do.

```
ltk voices use http://localhost:8880/v1                                         # says which models and voices it has
ltk voices use http://localhost:8880/v1 --model kokoro --voice af_heart --name kokoro
ltk voices use https://speech.example.com/v1 --model tts-1 --voice alloy        # another computer: treated as paid. If it is yours, add --free
```

If it wants a key: `ltk voices key http://localhost:8880/v1`. The key goes to that address only, and never unencrypted to another computer.

## Your own Python

A file with one function. It may use any model and any packages.

```python
# my_voice.py
from kokoro import KPipeline
model = KPipeline(lang_code="a")                    # loaded once, then kept while LTK records

def speak(text):
    sound = [audio for _, _, audio in model(text, voice="af_heart")]
    import numpy as np
    return np.concatenate(sound), 24000             # samples, and how many there are in a second
```

```
ltk voices use my_voice.py
```

- It runs in the `.venv` next to it if there is one, or in the Python you name with `--python PATH`. LTK's own packages stay out of its way.
- `speak` returns `(samples, rate)` or the path of a sound file. Samples can be a NumPy array, a PyTorch tensor or a list. If your model knows when each word is
  spoken, return `(samples, rate, words)` with `words = [("Take", 0.05, 0.31), ...]`, in seconds; LTK checks them against the sound before it trusts them.
- If it calls a service that costs money, write `PAID = True` in the file. LTK then records only when you ask.
- After a change to its code LTK records again. Changing a comment doesn't count.

## Any program

A program that writes a sound file. `"{out}"` stands for the file it should write. The text comes on its standard input, or in place of `"{text}"`.

```
ltk voices use --name piper --command piper -m en_US-lessac-medium.onnx -f "{out}"             # Linux, Windows, macOS
ltk voices use --name espeak --command espeak-ng -v en-us -w "{out}" "{text}"                  # Linux, Windows
ltk voices use --name samantha --command say -v Samantha --data-format=LEI16@24000 -o "{out}" "{text}"      # macOS
```

`--command` comes last: everything after it belongs to the program. Without `"{out}"`, LTK reads the sound from its standard output. No shell sees the text.
Add `--paid` before `--command` if it costs money.

## Where things are

| | macOS, Linux | Windows |
|---|---|---|
| Your choice, and what the tests measured | `~/.config/ltk/voices.json` | `%APPDATA%\ltk\voices.json` |
| Keys | `~/.config/ltk/keys.json` | `%APPDATA%\ltk\keys.json` |
| Recordings | `~/.cache/ltk/voice` | `%USERPROFILE%\.cache\ltk\voice` |

## When something is off

- **"words may be repeated or missing"**: LTK asked for the line again and still isn't sure. Listen to it. Rewording usually helps, or a respelling: `[Cooley](Kooley)`.
- **A name comes out wrong**: `[Cooley](Kooley)` in that line, or `voice.LEXICON["Cooley"] = "Kooley"` in the video file.
- **"UNSURE" in the test**: LTK can hardly find the words, so pictures may come early or late. That happens with very robotic or noisy voices. Return the word times from
  your own Python file, or take another voice.
