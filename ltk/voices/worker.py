"""Runs the user's voice file: one line of JSON in for each text, one out for its sound. It runs in the user's own Python, whichever
that is, so it needs nothing but the standard library."""
import array
import importlib.util
import json
import os
import sys
import traceback
import wave


def numbers(x):
    """Whatever holds the samples (NumPy, PyTorch, MLX, a list) as mono 16-bit samples."""
    for step in ("detach", "cpu"):
        x = getattr(x, step)() if hasattr(x, step) else x
    try:
        import numpy as np
    except ImportError:
        x = [float(v) for v in x]
        whole = max(map(abs, x), default=0) > 8
        return array.array("h", [max(-32768, min(32767, round(v if whole else v * 32767))) for v in x])
    x = np.asarray(x)
    if x.dtype.kind in "iu":
        x = x.astype(np.float64) / (2147483648 if x.dtype.itemsize == 4 else 32768)
    x = np.squeeze(x.astype(np.float64))
    if x.ndim == 2:
        x = x.mean(int(np.argmin(x.shape)))     # two channels
    if x.ndim != 1:
        raise ValueError("the samples have the shape %s: one row of numbers is expected" % (x.shape,))
    if not np.isfinite(x).all():
        raise ValueError("the samples aren't all numbers")
    return array.array("h", (np.clip(x, -1, 1) * 32767).round().astype("<i2").tobytes())


def answer(got, out):
    """speak() may return (samples, rate), (samples, rate, words), a path, or (path, words)."""
    words = None
    if isinstance(got, (tuple, list)) and len(got) == 2 and isinstance(got[0], (str, os.PathLike)):
        got, words = got
    if isinstance(got, (str, os.PathLike)):
        return {"path": os.path.abspath(os.fspath(got)), "words": words}
    if not isinstance(got, (tuple, list)) or len(got) not in (2, 3):
        raise ValueError("speak returned %s; it should return (samples, rate) or the path of a sound file" % type(got).__name__)
    if len(got) == 3:
        words = got[2]
    rate = int(got[1])
    if not 4000 <= rate <= 384000:
        raise ValueError("speak returned %r as the samples' rate; expected something like 24000" % (got[1],))
    data = numbers(got[0])
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(data.tobytes())
    return {"path": out, "words": words}


def main(path):
    replies = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)                               # what the file prints isn't an answer
    sys.path[0] = os.path.dirname(path)
    speak = None
    for line in sys.stdin.buffer:
        job = json.loads(line)
        try:
            if speak is None:
                spec = importlib.util.spec_from_file_location(os.path.splitext(os.path.basename(path))[0], path)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[spec.name] = mod
                spec.loader.exec_module(mod)
                speak = mod.speak
            r = answer(speak(job["text"]), job["out"])
            r["words"] = [[str(w[0]), float(w[1]), float(w[2])] for w in r["words"]] if r["words"] is not None else None
            r = json.dumps(r)
        except BaseException as e:
            tb = [f for f in traceback.extract_tb(e.__traceback__) if f.filename != __file__ and "importlib" not in f.filename]
            r = json.dumps({"error": "".join(traceback.format_list(tb[-3:]) + traceback.format_exception_only(type(e), e)).strip()})
        replies.write(r + "\n")
        replies.flush()


if __name__ == "__main__":
    main(sys.argv[1])
