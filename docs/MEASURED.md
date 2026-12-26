# Measured

The numbers behind the README's claims, with what went wrong. Single runs, not averages.

All on a laptop with an M2 and 8 GB, in use at the time.

**Making a video.** Two fresh agents (Claude Opus 5.6, the same settings) got the same brief in the same words, one after the other: a narrated video of 5 to 6 minutes at
1080p60 on why a bet in your favor can still ruin you, and look at frames from every scene before calling it done. One had stock Manim Community 0.22.1 with LaTeX, the other LTK.

| | Manim Community | LTK |
|---|---|---|
| From brief to finished video | 25.5 min | **16.1 min** |
| of that, waiting for commands | 14.5 min | **4.8 min** |
| Full-quality renders | 9.3 min for 9 (parts of the video) | **2.8 min** for 3 (the whole video) |
| Looking at drafts | 16 renders, about 5 min | 11 checks, 48 s |
| Code written | 1,477 lines | **508 lines** |
| Tokens the agent wrote | 112K | **87K** |
| Tokens in its context at the end | 284K | 246K |
| Cost at list prices | $4.51 | $4.05 |
| Video | 5:49 | 5:59 |

So LTK saved a third of the time, but only a tenth of the cost: its agent first reads about 45K tokens of guide and recipes, and it looked at more pictures (62 against 50).
Things to know about this comparison:

- It is one run each, and both videos came out well. Nobody outside the project has compared their quality.
- The Manim agent got a head start that Manim doesn't come with: LTK's narrator, with the time of every word.
- LTK had met this brief before, while it was being built (the first two rows below). Its guide and recipes don't mention the topic.
- LTK also renders finished scenes in the background while the agent works. That isn't in its render time.
- Someone changed LTK's own drawing code in the middle of the LTK run, which may have made it draw some scenes twice.

Earlier runs with LTK, each a fresh agent with a one-line brief that didn't ask for frames from every scene, which is most of why they used fewer tokens:

| Brief | Time | Tokens in context at the end | Video |
|---|---|---|---|
| Why a bet in your favor can still ruin you | 12.7 min | 163K | 5:54 |
| The same again, after fixing what that showed | 12.1 min | 162K | |
| How many different necklaces can you make? | 10.2 min | 148K | 6:59 |
| How can you split a secret among five people? | 19 min | 151K | 6:58 |
| How does a zebra get its stripes? | 34 min | 164K | 7:02 |

The last two ran at the same time on a computer that was short of memory. About six minutes of the first and ten of the second were spent waiting on a dropped
connection. The second also waited for background renders it could have ignored, and rebuilt a slow outline at every check; the guide and `check` now speak up
about both. Tokens haven't come down since the first runs: most of them are the agent's own thinking.

**Making it cheaper, 25 December 2026.** The LTK run in the first table was taken apart turn by turn, LTK was changed, and fresh agents made the same video again from the same words, with the same
model and settings. "Rests" is the share of the time in which nothing on screen moves for 2 s or more. Time here is the model's plus the commands'.

| | Before | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|
| Time | 16.3 min | 12.0 min | 18.6 min | 15.9 min |
| Turns | 38 | 24 | 26 | 31 |
| Tokens written | 87K | 70K | 95K | 91K |
| Cost at list prices | $4.05 | $3.01 | $3.93 | $3.84 |
| Words in the first draft (770 is right) | 932 | 1,023 | 1,223 | 875 |
| Final renders | 3, 178 s | 1, 78 s | 1, 27 s | 2, 97 s |
| Rests | 30% | 43% | 39% | 29% |

What changed before run 1: pictures chosen by how much they differ, `ltk edit`, a render that inspects its own file, Manim names that were missing, a shorter route in the guide. Before run 2: a corrected
number no longer redraws every scene, so scenes really are drawn ahead. Before run 3: `check` says how much the picture rests and what is said meanwhile, the length is given in lines, `ltk py`, `$25` in a Text.

- **The saving is small and uncertain**: 11% of the cost and 5% of the time on average, less than the runs differ among themselves. Three minutes of run 2 were a faulty wait loop of the agent's own.
- **Quality**: an agent that wasn't told which was which put the video from before ahead of run 1 (about 70% sure). Another, given three, put the one from before and run 3 level, and run 2 behind
  both (about 80% sure). The cheapest run was not the best video. The hint about rest came out of that comparison.
- **What's left is thinking**: about 70% of the tokens an agent writes; the model's own work is 70 to 80% of the time. LTK can't make that shorter; the agent's effort setting can. Not tried yet.

**Rendering.** That 5:54 video renders in 71 s using 205 MB. While LTK renders, an app that draws 60 frames a second drops between 0 and 0.3% of them
(`tests/late_frames.py`). Four scenes ported one to one from Manim (an equation morphing, a live graph, a large grid, epicycles), 10 s each, LaTeX cached for both:

| All four scenes | Manim Community 0.22, 1080p30 | LTK, 1080p30 | LTK, 1080p60 |
|---|---|---|---|
| CPU time | 59-67 s | 5.6 s | 5.7 s |
| Elapsed | 38-45 s | 12.5-13.1 s | 14 s |
| Peak memory | 604-905 MB | 152-174 MB | 158-173 MB |

That is with the Mac's hardware encoder. With the encoder LTK uses on Windows and Linux, measured on the same laptop: 20 s of CPU time at 1080p30 and 32 s at 1080p60,
9.7 and 13.6 s elapsed, 316 and 343 MB. The files are about half the size.
