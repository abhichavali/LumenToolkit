---
name: ltk
description: Make a 3Blue1Brown-style narrated explainer video with LTK (fast GPU renderer, local Phonon voice, 1080p60) on any topic - math first, also physics, PDEs, fluids, biology, chemistry, networking. Use when the user asks for an explainer, animated or 3b1b-style video ("make me a video on X", "explain X in a video", "animate this"), a series of them, or a study site around them.
argument-hint: <topic, or a path to notes/paper> [--minutes N] [--out DIR] [--script-only] [--site]
---

# Make a video with LTK

Request: `$ARGUMENTS`. Default length 7-10 minutes, default folder `~/Movies/LTK/<slug>/`. One file, `<slug>.py`, holds the whole video:
narration and picture together. You write it, `ltk check` reads it back to you in a second, `ltk render` makes the mp4.

The time goes into two things: having an idea worth watching, and typing the file once. Everything else is seconds. So think hard about the
idea, write the file in one go, and let the checker find mistakes instead of rereading your own code.

**Explain everything the viewer needs, fully.** The words carry the video as much as the picture does: what each step is for, what it means, an example with numbers, and why it's true. Someone who
knows only the prerequisites should follow every step without pausing to rebuild one. A longer video is fine if the time goes into explaining, and not if it goes into covering more. When something has to go, drop
a side idea and never the explanation of one that stays.

Setup check: `command -v ltk || ~/Code/LTK/install.sh`.

## 1. Find the idea (this is the video)

Read `craft.md` in this folder. Then settle these, in writing, in at most 20 lines at the top of the video file (as its docstring):
- **Open with**: which opening from craft.md, and what's on screen in the first 20 seconds.
- **Viewer**: what they already know, in one line. Everything else is explained the first time it's used, and an old fact the argument leans on gets a one-sentence reminder.
- **Why care**: the real problem behind the topic, as one concrete case, and what goes wrong or stays puzzling without the answer. It's told in the opening or right after it, before any machinery.
- **Essentials**: the three to six things this viewer must understand by the end (what it is, how it works, why it's true, where it stops being true), each with the scene that explains it and
  the example it's explained on. Everything on the list is explained, not mentioned. What isn't on it stays out.
- **Aha**: one sentence, and the one movement on screen that delivers it.
- **The picture**: the thing itself (a crowd of players, a hinged rod, a loop of wire, a grid being sheared), and what moves in it at each step. A graph follows
  the thing, on the same clock, or one point of it comes alive as the thing. Say for each scene what you'd see with the sound off. `check` counts graph scenes in a row: two at most.
- **The wish**: what the viewer would try first, what blocks it, and what they'd then wish were true, just before the aha.
- **The slow step**: the one step that gets a third of the video: what it's for, on small numbers, then said again another way, then why it always works.
- **Their doubt**: the best objection to the argument, in the viewer's words, and where it's answered: a sentence will often do. It needn't be a scene, and never the same place in every video.
- **Example**: the smallest case that still has the whole structure, with its real numbers, and why those numbers aren't special.
- **Chain**: the scenes in one line each, joined by "but" or "so". A "next" means the order is arbitrary: fix it.
- **Unlike the last two**: run `ltk script` on the user's two newest videos, if there are any, and name how this opening, turn and ending differ.

Check every number and formula with Python before it goes in a script, and every claim in words too: look for the case that breaks "always", "only", "must"
("evenly spaced points keep pairing up" is false for six). If the user gave a source, read all of it once.
Recall how the best-known video on this goes, and write down the one thing yours explains that it doesn't. If there isn't one, change the idea.

## 2. Write the file

Read `API.md` (everything there is to know; don't read the toolkit's source), and only the pages your picture needs:
`fields.md` (heat, waves, fluids, crowds, networks, molecules, cells), `play.md` (mechanics, light, chance, algorithms, neural nets),
`maps.md` (warped space, fractals, epicycles, implicit curves), `space.md` (3D beyond the basics). Then write the whole file: `colors(...)`, facts asserted in code,
small builder functions for anything used in two scenes, then the scenes. While writing:
- Talk as you would to one friend at a whiteboard, symbols as spoken. Most sentences run 15-30 words; under five, once a scene. Point at the picture ("this
  yellow strip", "these two arrows"), say what a step is for ("to see why", "what we want is"), and let the viewer do things ("if you slide this along, you'll find").
  "So" and "because" together at most ten times per 1000 words. Give them things to do ("imagine", "suppose"), and after
  a hard sentence an example or a second wording. "I" is for wondering and enjoying; "we" for working something out. `check` measures this.
- **Explain as you go** ("Explaining it" in craft.md). Before a step, say what we want and why this might get it. Then do it on the picture, in plain words and with the example's numbers. Then say why
  it's true, and what we now know that we didn't. The name and the symbol come after the meaning, one new term at a time. Don't read a formula out as its own explanation: say what it claims, what each part does, and put
  the numbers in. Wherever a careful viewer would ask "wait, why?", the next line answers. A reason doesn't need the word "because": "to see why", "what we want is" and "if it were bigger" carry one too.
- Every two or three minutes, and after any dense stretch, a sentence or two on where we are: what we were after, what we have, what's still missing.
- 1-3 sentences per `say`, ~140 words a minute with the pauses. Aim for the middle of the length you were asked for: 7-10 minutes is 1200 words, 5-6 is 770.
  Words are hard to count while writing, `say` lines aren't: **48 lines of about 25 words for 7-10 minutes, 30 for 5-6**, all scenes together. First drafts run a third over, and cutting
  one costs a whole round, so choose few ideas and explain them well. `ltk check --max 10` (the top of the length asked for) says how much is too much: then cut an idea, not the reasons or the examples.
- A line that describes something changes the picture, pinned to its word (`{"flip": ...}`). A reason, a doubt or an admission can run over a still
  frame: keep it. A simplification printed on screen is also said aloud.
- One picture that evolves beats five slides. Move, stretch, dim and copy what's already there before drawing something new.
- Every scene has its picture up by the first words, usually the last scene's object, carried over.
- Symbols come from the picture: `TransformFromCopy(bar, eq["h"][0])`. Dim what the line isn't about.
- After the aha, stop talking: `hold=3` or more, with nothing added.
- Leave space. Two or three things on screen, large; margins of half a unit; text at size 40 or more if it has to be read, never under 30.

## 3. Check, look, fix

`ltk check <slug>.py` prints each scene's length, problems by timestamp (overlaps, cut-off or tiny text, dead stretches, clichés), and one storyboard image per scene.
Fix the text findings first. Then Read each board once, as the viewer: does each frame show what its caption says? Is the eye drawn to one place?
After a fix, `check` collects only the pictures you haven't seen into one sheet, `new.jpg`: Read that, not the boards again.
Look at moving moments with `ltk still <slug>.py 'scene@phrase' 'scene@12.5'` (several at once make one image). Two or three rounds is normal.

Before polishing the picture, read the words alone (`ltk script <slug>.py`) as someone who knows only the prerequisites. Mark every term used before it's
explained, every conclusion without its reason, every sentence that would survive with another topic's name in it. Then go down the list of essentials, and for each one point to the lines that say
what it's for, what it means, an example, and why it's true. Where one is missing, write it: a thin explanation is as much a fault as an overlap, and `check` can't see it. Check that nothing gives the aha away early,
and that what the viewer needs in order to feel it was planted before it. For a video that matters, have one fresh agent do this read: it takes two
minutes and finds things you can't see. Tell it what the viewer knows, and ask for every place where it had to fill in a step itself, and for the main idea explained back in its own words.
What it gets wrong or leaves vague, the script didn't explain.

## 4. Render

`ltk render <slug>.py` voices the narration (first time only), renders 1080p60 to `out/<slug>.mp4` with captions, chapters and a poster, and reuses
every scene that didn't change. It runs at low priority in one process, so the user can keep working. Look at 4-6 stills from places you haven't checked.
`ltk watch <slug>.py` opens a live preview the user can scrub while you edit; offer it when they want to give notes: they can copy a reference like `flipping@12.4`.

Tell the user: the path, the length, the chapters, and plainly what you think is still weak.

## Longer work
- **Over ~12 minutes, or a series**: settle the idea and the chain for all parts first and get the user's go-ahead. Then one file per part, each written by one
  agent given: this skill, the shared `colors`/builders file, and its part of the chain. Don't split a part between agents: the picture has to stay continuous.
- **The user wants to approve the script first** (or `--script-only`): write the file with narration and one-line comments for the picture, show them `ltk script`.
- **A website around the videos** (chapters, transcript, checkpoints that pause for the viewer, chat): `site.md`.
