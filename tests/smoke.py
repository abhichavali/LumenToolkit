"""python tests/smoke.py   Makes a small video the way an agent does, with the installed `ltk` command: formulas, a shader, 3D, a simulation and code
in a monospaced font; check, stills, render. With the voice on this computer, also one scene with real speech. The results stay in tests/out/smoke, to look at."""
import os
import platform
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
SCENES = ["rewrite_a_line", "domain_coloring", "slice_and_lift", "stripes_from_noise", "watch_your_code"]


def run(*args, voice="off", most=240):
    t = time.time()
    p = subprocess.Popen([shutil.which("ltk") or sys.exit("no `ltk` command on the PATH"), *args], cwd=OUT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", env={**os.environ, "LTK_VOICE": voice, "PYTHONFAULTHANDLER": "1"})
    try:
        out, err = p.communicate(timeout=most)
    except subprocess.TimeoutExpired:       # say where it was: faulthandler prints every thread's stack
        p.send_signal(getattr(signal, "SIGABRT" if os.name == "posix" else "SIGTERM"))
        out, err = p.communicate(timeout=30)
        err += f"\nstill running after {most} s"
    print(f"$ ltk {' '.join(args)}   ({time.time() - t:.1f} s, exit {p.returncode})\n{out}{err}", flush=True)
    assert p.returncode == 0, "that failed"
    return out


if __name__ == "__main__":
    import av
    import numpy as np

    from ltk.render import gl
    OUT = os.path.join(HERE, "out", "smoke")
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    card = gl().ctx.info["GL_RENDERER"]
    print(platform.platform(), "| Python", platform.python_version(), "|", card, "|", gl().ctx.info["GL_VERSION"])
    small = ["--height", "180", "--fps", "8"] if "Apple Software" in card else []      # a Mac without a graphics card, such as GitHub's: a tenth of a second for each picture
    code = "\n\n".join(run("recipe", n).strip() for n in SCENES)
    with open(os.path.join(OUT, "smoke.py"), "w", encoding="utf-8") as f:
        f.write('"""Smoke: 2πr × ½"""\nfrom ltk import *\n\n' + code.replace("@scene", "\n@scene") + '''


@scene
def spoken(s):
    a = Tex("e^{i\\\\pi} + 1 = 0")
    s.say("Take the list, and flip it around.", Write(a), {"flip": a.animate.rotate(PI)})
''')
    run("check", "smoke.py")
    run("still", "smoke.py", "spoken@flip", "slice_and_lift@4", "-o", "stills.jpg")
    run("render", "smoke.py", "--draft", *small)
    with av.open(os.path.join(OUT, "out", "smoke.draft.mp4")) as c:
        v, a = c.streams.video[0], c.streams.audio[0]
        long = [float(x.duration * x.time_base) for x in (v, a)]
        size, n = (v.codec_context.width, v.codec_context.height), v.frames
        light = [f.to_ndarray(format="gray").mean() for i, f in enumerate(c.decode(video=0)) if i % 30 == 0]
    print(f"{size[0]}x{size[1]}, {n} pictures, {long[0]:.2f} s of picture, {long[1]:.2f} s of sound, brightness {min(light):.1f} to {max(light):.1f}")
    assert abs(long[0] - long[1]) < .1 and n > 300 and max(light) > 5 and np.std(light) > 1
    from ltk import voice
    if voice.ready():
        run("render", "smoke.py", "--scene", "spoken", *small, voice="on")
        clip = voice.cached("Take the list, and flip it around.")
        print(f"{voice.voices.get().about}: {clip.dur:.2f} s, " + ", ".join(f"{w.text} {w.start:.2f}" for w in clip.words))
        assert len(clip.words) == 7 and 1.5 < clip.dur < 4
    else:
        print("no speech: the voice isn't on this computer")
    print("smoke ok")
