<div align="center">

# LTK

**Ask a coding agent for an explainer video. Get one worth watching.**

<img src="docs/demos/zebra.webp" width="830" alt="A plain gray zebra grows its stripes from random noise">

*Nobody drew these stripes. Two chemicals spread through the skin at different speeds, and this is what's left.*<br>
*From [How a zebra gets its stripes](examples/zebra/zebra.py), seven minutes, written by an agent from a one-line brief.*

</div>

LTK (Lumen Toolkit) makes narrated videos in the style of 3Blue1Brown. The agent writes one Python file, checks it in seconds, and renders it at 1080p60 in the
background while you keep working. Mathematics is its home ground; physics, chemistry, biology, fluids and networks work too.

## Start

macOS or Linux:

```bash
git clone -b ltk https://github.com/abhichavali/LumenToolkit.git
cd LumenToolkit && ./install.sh
```

Windows:

```powershell
git clone -b ltk https://github.com/abhichavali/LumenToolkit.git
cd LumenToolkit
powershell -ExecutionPolicy Bypass -File install.ps1
```

There is no LaTeX, ffmpeg or Python to install first. That gives you a private Python, the `ltk` command, a voice, and a skill for your coding agent. Then ask for a video there:

| In | Type |
|---|---|
| [Claude Code](https://claude.com/claude-code), Cursor | `/ltk why the harmonic series diverges --minutes 5` |
| Codex | `$ltk why the harmonic series diverges --minutes 5` |
| Gemini CLI and others | `Use the ltk skill: why the harmonic series diverges, 5 minutes` |

The installer puts the skill in `~/.claude/skills` for Claude Code and in `~/.agents/skills`, where the others look. An agent that looks somewhere else needs a copy of
`~/.agents/skills/ltk` there. If yours runs commands in a sandbox, let `ltk` run outside it: it uses the graphics card, and keeps its voice and its cache in `~/.cache/ltk`.

A voice is included. To use another one, or your own, see [Voice](#voice).

## Made with LTK

Ten scenes from the [examples](examples), sped up and without their sound. Each links to the Python that drew it.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/demos/wake.webp" width="100%" alt="Why does a wire sing in the wind? The flow past it is really solved."><br><b><a href="examples/fields/fields.py">Fluids</a></b><br>Why does a wire sing in the wind? The flow past it is really solved.</td>
<td width="50%" valign="top"><img src="docs/demos/burning.webp" width="100%" alt="Why is a flame hot? Every bond is broken and made in view."><br><b><a href="examples/fields/fields.py">Chemistry</a></b><br>Why is a flame hot? Every bond is broken and made in view.</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/demos/ions.webp" width="100%" alt="Nobody pushes the ions, so why do they cross the membrane?"><br><b><a href="examples/fields/fields.py">Biology</a></b><br>Nobody pushes the ions, so why do they cross the membrane?</td>
<td width="50%" valign="top"><img src="docs/demos/packets.webp" width="100%" alt="How do two computers share a line without ever talking?"><br><b><a href="examples/tcp/tcp.py">Networking</a></b><br>How do two computers share a line without ever talking?</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/demos/cube.webp" width="100%" alt="One straight cut through a cube. How many sides can it have?"><br><b><a href="examples/space/space.py">Geometry</a></b><br>One straight cut through a cube. How many sides can it have?</td>
<td width="50%" valign="top"><img src="docs/demos/fractal.webp" width="100%" alt="Which starting points stay, and which run away?"><br><b><a href="examples/maps/maps.py">Complex numbers</a></b><br>Which starting points stay, and which run away?</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/demos/poles.webp" width="100%" alt="Two dots that tell you when a bridge will sway."><br><b><a href="examples/poles/poles.py">Differential equations</a></b><br>Two dots that tell you when a bridge will sway.</td>
<td width="50%" valign="top"><img src="docs/demos/moth.webp" width="100%" alt="Does a moth that wanders at random ever find its lamp?"><br><b><a href="examples/moth/moth.py">Probability</a></b><br>Does a moth that wanders at random ever find its lamp?</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/demos/dials.webp" width="100%" alt="A safe that opens for any three of five people, and tells two of them nothing."><br><b><a href="examples/secret/secret.py">Cryptography</a></b><br>A safe that opens for any three of five people, and tells two of them nothing.</td>
<td width="50%" valign="top"><img src="docs/demos/lens.webp" width="100%" alt="Why is a lens thick in the middle? Follow the light's clock."><br><b><a href="examples/play/play.py">Optics</a></b><br>Why is a lens thick in the middle? Follow the light's clock.</td>
</tr>
</table>

## What the agent writes

```python
from ltk import *
colors({"f": BLUE, "g": YELLOW})

@scene
def flipping(s):
    a = Tex("f * g")
    s.say("Take the list, and flip it around.",
          Write(a),                              # starts with the narration
          {"flip": a.animate.rotate(PI)})        # starts when the word "flip" is spoken
    s.play(FadeOut(a, UP))
```

Animations are pinned to spoken words, so nobody computes run times, and nothing has to be retimed when a line changes. The vocabulary is Manim's (`Tex`, `Axes`,
`FadeIn`, `.animate`, `next_to`), because agents already know it. The engine underneath is new.

## What it can draw

<img src="docs/gallery.jpg" width="100%" alt="Sixteen frames: surfaces, flows, fractals, light, networks, phase portraits, a small neural net, sorting">

| | |
|---|---|
| Math | formulas that rewrite themselves, graphs, areas, vectors, linear maps, complex maps, epicycles, curves given by equations, overlaps with their true area, areas that pour into boxes, vector fields and flows, cutting and tiling, fractals down to a trillionth |
| Things | crowds whose people sort and stack themselves, coins, scales, tanks, dials, clocks, and line drawings of 38 everyday objects |
| The Earth | real coastlines on a globe or in five projections that slide into one another, places, shortest routes |
| 3D | surfaces, solids, cuts that lift off flat, shadows, level curves, fields, a camera that can fly, or land as a flat picture |
| Physics | pendulums, orbits, collisions, ropes, light rays and wavefronts; heat, waves, reactions and flow past any shape, really solved |
| Chemistry and biology | molecules from SMILES, reactions atom by atom, electron clouds, membranes with a door for each ion, nerves that light up, DNA, gases, epidemics, selection |
| Computing and chance | logic circuits drawn from their formulas, networks with traffic and queues, secrets shared in public, filters sliding over a picture, searches, sorting, your own code as it runs, small neural nets, dice, cards, samples |
| Sound | tones that follow the picture, clicks for collisions and counts |

`ltk recipe` lists more than a hundred tested patterns, each a scene to copy and change.

## Next to stock Manim

LTK borrows [Manim Community](https://www.manim.community)'s vocabulary and replaces everything under it. Manim is a general animation library for people who write
scenes by hand; LTK is narrower, made for narrated explainers written by agents.

| | Manim Community | LTK |
|---|---|---|
| Narration | a plugin, or your own recording | built in, with any [voice](#voice) you like |
| Timing | you set run times and waits, or place bookmarks with the plugin | animations are pinned to spoken words |
| Formulas | LaTeX or Typst, installed separately | LaTeX syntax, nothing to install |
| Looking at minute four | runs the scene from its start | draws that frame directly |
| Finding mistakes | watch the video | `ltk check` lists overlaps, cut-off text and dead stretches in seconds |

The same four scenes, ported one to one, 10 seconds each at 1080p30, formulas already typeset, on a laptop with an M2 and 8 GB:

| | Manim Community 0.22 | LTK, encoding on the processor | LTK, with a hardware encoder |
|---|---|---|---|
| CPU time | 59-67 s | **20 s** | **5.6 s** |
| Peak memory | 604-905 MB | **316 MB** | **152-174 MB** |

LTK uses the hardware encoder on a Mac, and the processor on Windows and Linux.

And a whole video, made by two fresh agents from the same brief, one run each:

| | Manim Community 0.22 | LTK |
|---|---|---|
| From brief to finished video | 25.5 min | **16.1 min** |
| Code written | 1,477 lines | **508 lines** |
| Tokens written | 112K | **87K** |
| Cost at list prices | $4.51 | $4.05 |

LTK gets there by drawing and encoding only the frames that change, on the graphics card where there is one, in a single process that makes way for your other
programs. [docs/MEASURED.md](docs/MEASURED.md) has the details, and what went wrong.

## Voice

The narration is spoken on your own computer by [Phonon](https://huggingface.co/gradium/phonon-31m-en), a small open model by Gradium that installs with LTK
(115 MB). There is no account, no key and no cost, and nothing you write leaves the machine. It has 42 voices: `ltk voices` lists them, `ltk voices hear Hugh` plays
one, `ltk voices use Hugh` picks it.

You can also bring your own:

```
ltk voices use openrouter/hexgrad/kokoro-82m/af_heart                       # any speech model on OpenRouter
ltk voices use http://localhost:8880/v1 --model kokoro --voice af_heart     # any server with OpenAI's speech API
ltk voices use my_voice.py                                                  # your own Python: def speak(text): return samples, rate
ltk voices use --command piper -m en_US.onnx -f "{out}"                     # any program that writes a sound file
```

LTK tests the voice, finds the time of every word in it, and brings it to the same pace and loudness, so the pictures land on the words whoever speaks.

A service that costs money gets your narration text, but only when you ask for a recording. LTK says the price first and keeps every line, so you don't pay for the same
one again next time. [All about voices](docs/VOICES.md).

**Licences.** Phonon 31M is under Apache 2.0, so you may use the narration commercially. Phonon 13M, a smaller model you can choose instead, is under CC BY-NC 4.0,
which doesn't allow commercial use. Gradium asks that you tell listeners the voice is synthetic.

## Commands

The agent runs these for you. They are just as usable by hand.

| Command | What it does |
|---|---|
| `ltk check video.py` | Builds the video, lists problems (overlaps, text off screen, long silences, how much of the time the picture stands still), and draws one storyboard per scene. The next check shows only the pictures that changed. A few seconds for a 5-minute video. New narration is recorded in the background, unless the voice costs money. |
| `ltk edit video.py` | Makes many changes at once, from blocks of old and new text, and checks the result. |
| `ltk still video.py 'scene@phrase'` | Full-size frames at a spoken phrase or a time. `'scene@12..15'` is a strip of six. |
| `ltk watch video.py` | Live preview in the browser. It reloads when the file changes. |
| `ltk render video.py` | 1080p60 mp4 with captions, chapters and a poster, in `out/`. Unchanged scenes are reused, also after an update of LTK if they still look the same; `--fresh` draws them all again. Then it looks at the finished file: format, sound, the longest silence, and a sheet of its pictures. `--draft` is a quick 720p30 look that doesn't wait for the voice. |
| `ltk voices` | Lists the voices, and lets you hear, choose or add one. |
| `ltk py facts.py` | Runs Python with numpy and LTK at hand, to check the numbers a video states. |
| `ltk recipe [name]` | Tested animation patterns to adapt. |
| `ltk site`, `ltk serve`, `ltk guide` | A study page for finished videos: a table of contents, transcript, checkpoints, quizzes, a study guide, six dark themes. |

## In this folder

| Path | What |
|---|---|
| `ltk/` | The engine. `docs/INTERNALS.md` explains it. |
| `plugin/skills/ltk/` | What the agent reads: `SKILL.md` (workflow), `craft.md` (how to tell the story), `API.md` (the basics on one page), and a page each for simulations, mechanics and algorithms, maps, and 3D, read only when needed |
| `examples/` | Seven full videos (`fft`, `moth`, `poles`, `kalman`, `tcp`, and `zebra` and `secret`, made by fresh agents from one-line briefs) and four sets of short scenes (`fields`, `play`, `maps`, `space`) |
| `docs/` | How the engine works, what was measured, and notes on story and picture |
| `tools/align/` | How the network that finds the words in the narration was trained |
| `tests/` | Plain scripts: `.venv/bin/python tests/test_core.py`. `tests/bench.py` measures rendering. |

## Licence

LTK is [BSD 3-Clause](LICENSE): use it, change it, sell what you make with it, and keep the notice. The fonts and MathJax inside it have
[their own open licences](ltk/assets/tex/LICENSES.txt), and so does each voice: check [Voice](#voice) before you use a video commercially.

## Thanks

To Grant Sanderson, whose [3Blue1Brown](https://www.3blue1brown.com) videos set the standard, and to the [Manim](https://github.com/ManimCommunity/manim)
community, whose vocabulary LTK borrows. LTK is not affiliated with either. Formulas are set by [MathJax](https://www.mathjax.org) in Computer Modern, words in
Latin Modern, and coastlines are from [Natural Earth](https://www.naturalearthdata.com).
