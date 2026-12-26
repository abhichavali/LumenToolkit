# LTK internals (contract for people working on the toolkit)

LTK replaces Manim for agents. Vocabulary is manimgl's (Tex, Axes, FadeIn, .animate, next_to, LaggedStart...), the
engine is not: every property of a mob is a track over scene time, so any frame is a pure lookup, drawn by Skia on the
GPU and encoded by the hardware H.264 encoder.

- `ltk/geom.py`   outlines, affines (6-tuples), morphing
- `ltk/mob.py`    Timed (get/put/key), Mob, Group, Live, ValueTracker, CLOCK, constants, colors
- `ltk/anim.py`   animations: each writes segments onto tracks; nothing runs per frame
- `ltk/shapes.py` Tex, Text, shapes, Axes, planes, Image, Shader, TracedPath ...
- `ltk/scene.py`  Scene (add, play, wait, say, frame), @scene, loading a video file
- `ltk/space.py`  3D: Space (its own camera, a small GL renderer drawn in bands), `ltk/solids.py` cuts, hulls, nets
- `ltk/sim.py`    heat, waves, reactions, flow, crowds, gas: solved once, then read by time; Field and Particles draw them
- `ltk/models.py` networks, traffic, trees, molecules, membranes, DNA; `ltk/kit.py` code listings, arrays, bars
- `ltk/physics.py` mechanics and light; `ltk/play.py` chance, algorithms, small neural nets
- `ltk/maps.py`   warps, fractals, epicycles, implicit curves, cutting and tiling
- `ltk/cli.py` `work`: the background process `check` starts. It records missing narration, then renders the scenes that seem finished into the
  same cache `render` uses: those whose code was the same at two checks in a row, and, from the second check on, those without findings. It stops when `render` starts, or when its scene is edited. `LTK_AHEAD=0` turns the second part off.
- `ltk/system.py`  what differs between macOS, Linux and Windows: priorities, processes, locks. The GL context and the choice of encoder are in `render.py`
- `ltk/earth.py`  coastlines (`assets/land.bin`: Natural Earth 1:110m land, public domain, in hundredths of a degree), WorldMap and its projections, sp.earth
- `ltk/props.py`  things with a body: Crowd (people who sort, stack and change color), Coins, Scales, Tank, Dial, Clock, Bulb, Gear, Keyboard, the line drawings of Thing, and the colors of light (wavelength, kelvin)
- `ltk/logic.py`  Logic: reads formulas into gates, lays them out in columns, routes the wires, and runs signals through
- `ltk/forms.py`  shapes from shapes (exact areas), flow lines, Wire (a curve colored by a value along it), ManimGL's small helpers
- `ltk/sound.py`  Sound and Clicks, mixed under the voice
- `ltk/recipes.py` the tested patterns `ltk recipe` prints
- `ltk/render.py` Painter (draws one frame), video encoding, stills, contact sheets
- `ltk/h264.py` frames where nothing changed, written as ten bytes instead of going through the encoder (which tops out at about 200 pictures a second)
- `ltk/cli.py` `edit`: changes a file by blocks of old and new text; what fits is changed, the rest is reported, and the file as it was stays in `.ltk/<name>.before`
- `ltk/compat.py` names people know from Manim that LTK had no use for itself: each is a few lines on top of what's there
- `ltk/check.py`  lints (text output), storyboards (the end of every line, and the moments that look least like those), and which pictures their reader has already seen (from the files' times of last access)
- `ltk/voice.py`  narration with word times, for any voice: reads the maths, splits long lines, sets pace, pauses and loudness, keeps the cache
- `ltk/voices/`   the voices: the interface `Engine` and which one is used (`__init__.py`), Phonon, services (OpenRouter and servers like it), the user's own file
  or program, and `ltk voices` (`menu.py`). A new kind is a subclass with `speak` and `read`, and a line in `KINDS`
- `ltk/mathtex.py` TeX -> outlines
- `ltk/align.py`  finds the words in the narration (`assets/align.npz`), see "Word times"
- `ltk/cli.py`    the `ltk` command

Frame: 128/9 x 8 units, y up, origin at center, points are numpy 3-vectors. Output 1920x1080 at 60 fps (or 30).

## A video file (what an agent writes)
```python
from ltk import *
colors({"f": BLUE, "g": YELLOW})

@scene
def flipping(s):                     # scenes play in file order
    a = Tex("f * g")
    s.say("Take the list, and flip it around.",
          Write(a),                              # starts with the narration
          {"flip": a.animate.rotate(PI)})        # starts when the word "flip" is spoken
    s.play(FadeOut(a, UP))
```

## CLOCK and tracks
Building: `CLOCK.t is None`, `get(k)` returns the latest value, `put(k, v)` sets it (recorded as a step if scene time has
moved on since the mob was born). Drawing: `CLOCK.t = t`, `get(k)` returns the value at t. `key(k, t0, t1, value, ease, fn,
a=start)` animates. `DEF` on the class lists properties and defaults; add your own keys in a subclass's DEF and
`.animate.your_method()` will tween anything your_method changes with `put`.

## Custom-drawn leaves (3D viewport etc.)
A Mob subclass with `drawable()` returning True and a method
`paint(self, canvas, view)` draws itself. The canvas is in world units, y up, with this leaf's own `m` transform and
the camera applied; opacity (op * fade) is applied for you. `view.px` = pixels per world unit right now (stroke width w
means w * 0.01 world units, constant on screen under camera zoom: use `view.stroke(w)` for the width in canvas units).
`view.leaf(canvas, mob_leaf)` draws any ordinary leaf. During paint CLOCK.t is set, so get() and trackers return
values at this frame's time. It must also define `_bbox1()` -> (x0, y0, x1, y1) in world units (after its own `m`), and
`until(t)` (inherited: constant on [t, until)); a leaf whose picture depends on trackers or now() should be wrapped by
the user in live(), or override `until` to return t while something it reads is changing.

## Staying out of the user's way
A render is one process at UTILITY priority. After a frame that keeps the GPU busy for more than 10 ms it rests for a moment (`REST` in `render.py`), so other apps
still get their frames: `tests/late_frames.py` measures that with a stand-in app. moderngl frees nothing by itself: whatever a scene allocates on the GPU must be released with it.
But not too early: skia reads a texture when the frame is flushed, not when it's drawn, so nothing a frame shows may be released or drawn over before the next one starts
(`Painter.frame` counts them, `_GPU.showing` in `space.py` keeps track).
Scenes last a whole number of 1/30 s, so a longer first scene doesn't change which frames the later ones have, and their cached mp4s stay valid. The cache key covers the scene's own
code and timing, and every module that can change a picture (`_engine`). "Its own code" is what it reaches in the file (`_needs`). The docstring and top-level
`assert`s are left out: agents check their numbers there, and one corrected number would otherwise redraw every scene.
When only `_engine` differs, `looks_same` compares the finished scene with what this LTK would draw: the file's keyframes, one every 2 s, and enough other frames to see everything
the scene shows, and every value it rests at for a quarter of a second, at least once. If no 8 x 8 block of pixels is off by more than 12 of 255, on average over the block, the file
is kept under its new name. That takes 10 to 20 s for a whole video, once per update. What it can't see: a change smaller than that, or one that shows only while something moves
between two samples. `ltk render --fresh` draws everything again. Very dense moving crowds (`moth.to_count`) compress worse than the limit and are drawn again.

## Word times
Most voices give sound and no times. `align.py` listens to the sound: a small network scores each 10 ms against each letter of the text, and the best path through the letters in
order gives the times. Then `voice.py` moves the words next to a pause onto the sound itself. There are two networks, both trained on Phonon only: `align.npz` on the 13M model
(30 voices, 4.3 hours) for Phonon, and `align_wide.npz` on both models (7.5 hours, six voices held out) for every other voice. The second heard the speech bent in many ways: vocal
tract, speed, tone, noise, rooms, a phone's band. An engine that sends its own times is believed if its test shows them within 80 ms of what the network hears.

In finished Phonon 13M clips, against 33 word starts read off spectrograms before looking at the computed ones: median 17 ms, worst 77 ms. Phrases spoken apart and joined at known times
without a pause are harder. There, with the network that LTK uses for each:

| Voices | Joins | Median | Over 50 ms | Worst |
|---|---|---|---|---|
| Phonon 13M, 12 voices (all heard in training) | 360 | 13 ms | 4% | 153 ms |
| Phonon 31M, 17 voices | 510 | 18 ms | 6% | 213 ms |
| macOS `say`, 6 natural voices | 140 | 14 ms | 4% | 74 ms |
| macOS `say`, 8 robotic voices | 240 | 16 ms | 12% | 286 ms |
| NeuTTS, 16 voices, where the voice said the text | 138 | 16 ms | 0% | 44 ms |
| NeuTTS, all clips | 480 | 16 ms | 14% | 2 s |

Neither `say` nor NeuTTS was heard in training. Two of the NeuTTS voices say words that aren't in the text, and no aligner can place those: a transcript by Whisper sorted them out, by one
rule for all engines (every third clip, letters at least 85% alike). The other rows hardly change under that rule. With `align.npz`, `say` had 23% over 50 ms. No service was tested.

A voice sometimes repeats a phrase ("from side to side to side") or skips a word. The aligner's `doubt` and the length of each word show it (for Phonon 13M: 99% of repeated pairs of words,
78% of missing long words, 7% of missing short ones). Such a take is thrown away for the next: up to eight times with Phonon, twice with a voice that costs money, else three times. Other
voices are then tried sentence by sentence. If nothing helps, the best take is used and there is a warning. The same text, voice and seed give the same Phonon samples, to one step of 16 bits.

## Rendering API (ltk/render.py)
```python
v = load("video.py")                # -> Video: .scenes [Scene], .duration, .path; Scene: .name, .start, .duration, .beats, .t
still(v, t, width=960) -> np.uint8 array (h, w, 3)      # any video time, ~10-30 ms
frame(scene, t, width=960)                              # scene-local time
render(v, "out.mp4", fps=60, height=1080, progress=fn)
```
`Scene.beats`: list of Beat(t0, t1, text, clip, cues) with scene-local times; `clip.words` has word times.

After `ltk render video.py`: `out/<name>.mp4`, `out/<name>.vtt` (captions), `out/<name>.json`:
`{"title", "duration", "file", "chapters": [{"title", "t"}], "checkpoints": [{"id", "prompt", "t"}], "transcript": [{"t0", "t1", "text"}], "poster": "<name>.jpg"}`.
