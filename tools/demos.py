"""Cut the README's moving pictures out of the finished example videos: docs/demos/<name>.webp

    .venv/bin/python tools/demos.py [name ...]        needs examples/<video>/out/<video>.mp4 (ltk render)
"""
import os
import sys

import av
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#       name: (video, from, to in seconds, times real speed, frames a second, width, quality)
CLIPS = {
    "zebra": ("zebra", 9.5, 21, 1.5, 16, 960, 60),
    "wake": ("fields", 136, 150, 2.5, 12, 480, 30),
    "cube": ("space", 31, 55, 3, 14, 560, 65),
    "poles": ("poles", 253, 270, 2, 14, 560, 55),
    "fractal": ("maps", 115, 133, 3, 9, 480, 45),
    "burning": ("fields", 303, 332, 3.5, 14, 560, 65),
    "packets": ("tcp", 372, 390, 2.5, 14, 560, 65),
    "ions": ("fields", 249, 266, 2, 12, 480, 40),
    "dials": ("secret", 326, 350, 3, 14, 560, 65),
    "lens": ("play", 36, 62, 3.5, 14, 560, 60),
    "moth": ("moth", 122, 141, 2.5, 14, 560, 50),
}


def cut(name):
    video, t0, t1, speed, fps, width, quality = CLIPS[name]
    frames, due = [], t0
    with av.open(os.path.join(ROOT, "examples", video, "out", video + ".mp4")) as c:
        s = c.streams.video[0]
        s.codec_context.thread_type = "AUTO"
        c.seek(int(t0 * av.time_base))
        for f in c.decode(s):
            if f.time >= t1:
                break
            if f.time >= due - 1e-6:
                frames.append(f.to_image().resize((width, width * 9 // 16), Image.LANCZOS))
                due += speed / fps
    out = os.path.join(ROOT, "docs", "demos", name + ".webp")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    each = round(1000 / fps)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=[each] * (len(frames) - 1) + [1200], loop=0, quality=quality, method=4)
    print(f"{name}: {len(frames)} frames, {len(frames) / fps:.1f} s, {os.path.getsize(out) / 1e3:.0f} KB", flush=True)


if __name__ == "__main__":
    for n in sys.argv[1:] or CLIPS:
        cut(n)
