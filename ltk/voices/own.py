"""The user's own voice: a Python file with a function `speak(text)`, or any program that writes a sound file."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading

from . import WINDOWS, BadSound, Engine, NoVoice, sound

FIRST, LINE = 900, 300      # seconds that a file may take for its first line (it loads a model, perhaps downloads it), and for a later one


class Python(Engine):
    """Runs the file in its own process, and in its own Python if there's a `.venv` next to it, so it can use any packages. The process
    stays open while LTK records, so its model loads once."""
    kind = "python"

    def __init__(self, name, entry):
        super().__init__(name, entry)
        self.file, self.proc, self.log, self.code = entry["file"], None, None, ""

    paid = property(lambda self: bool(self.entry.get("paid")))
    takes = property(lambda self: 2 if self.paid else 3)

    @classmethod
    def read(cls, name, python="", paid=None, called="", **other):
        if not name.endswith(".py"):
            return None
        file = os.path.abspath(os.path.expanduser(name))
        if not os.path.isfile(file):
            raise NoVoice(f"There's no file {file}")
        with open(file, encoding="utf-8") as f:
            try:
                tree = ast.parse(f.read(), file)
            except SyntaxError as e:
                raise NoVoice(f"{file}, line {e.lineno}: {e.msg}") from None
        if not any(isinstance(n, ast.FunctionDef) and n.name == "speak" for n in tree.body):
            raise NoVoice(f"{file} needs a function speak(text) that returns (samples, rate) or the path of a sound file")
        says = any(isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "PAID" for t in n.targets) and getattr(n.value, "value", False) for n in tree.body)
        beside = [os.path.join(os.path.dirname(file), v, *(("Scripts", "python.exe") if WINDOWS else ("bin", "python"))) for v in (".venv", "venv")]
        python = os.path.abspath(os.path.expanduser(python)) if python else next(filter(os.path.exists, beside), "")
        return called or os.path.splitext(os.path.basename(file))[0], {"file": file, "python": python, "paid": says if paid is None else paid}

    def identity(self):
        """The code itself, so that a change of the file is a new voice, and a change of a comment isn't."""
        if not self.code:
            try:
                with open(self.file, encoding="utf-8") as f:
                    self.code = hashlib.sha256(ast.dump(ast.parse(f.read())).encode()).hexdigest()[:16]
            except (OSError, SyntaxError):
                self.code = self.entry.get("code", "")      # moved or broken: what it has recorded stays valid
        return [self.kind, self.code]

    def problem(self):
        if not os.path.isfile(self.file):
            return f"The voice {self.name!r} was the file {self.file}, which is gone. Put it back, or choose another voice: ltk voices"
        return ""

    def _start(self):
        self.log, self.answers = tempfile.TemporaryFile(), queue.Queue()
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        try:
            self.proc = subprocess.Popen([self.entry.get("python") or sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "worker.py"), self.file],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, env=env, cwd=os.path.dirname(self.file))
        except OSError as e:
            raise NoVoice(f"{self.entry.get('python')} doesn't run ({e.strerror}). Name the Python for {self.file}: ltk voices use {self.file} --python PATH") from None

        def listen(pipe, answers):
            for line in pipe:
                answers.put(line)
            answers.put(None)
        threading.Thread(target=listen, args=(self.proc.stdout, self.answers), daemon=True).start()

    def speak(self, text, take):
        first = self.proc is None
        if first:
            self._start()
        with tempfile.TemporaryDirectory(prefix="ltk-") as d:
            try:
                self.proc.stdin.write(json.dumps({"text": text, "out": os.path.join(d, "a.wav")}).encode() + b"\n")
                self.proc.stdin.flush()
                line = self.answers.get(timeout=FIRST if first else LINE)
            except queue.Empty:
                self.close()
                raise NoVoice(f"{self.file} took over {(FIRST if first else LINE) // 60} minutes for one line") from None
            except OSError:
                line = None
            if line is None:
                said = self._last_words()
                self.close()
                raise NoVoice(f"{self.file} stopped while it was speaking.{said}")
            r = json.loads(line)
            if "error" in r:
                self.close()
                raise NoVoice(f"{self.file} failed:\n{r['error']}")
            try:
                return sound(r["path"]), [(str(w), float(a), float(b)) for w, a, b in r["words"]] if r.get("words") else None
            except FileNotFoundError:
                self.close()
                raise NoVoice(f"{self.file}: speak returned the path {r['path']}, and there's no such file") from None
            except (ValueError, TypeError):
                self.close()
                raise NoVoice(f"{self.file}: the word times must be a list of (word, start, end), in seconds") from None

    def _last_words(self):
        self.log.seek(0)
        t = self.log.read().decode("utf-8", "replace").strip().splitlines()[-6:]
        return " It said:\n" + "\n".join(t) if t else ""

    def close(self):
        p, self.proc = self.proc, None
        if p:
            p.kill()
            p.wait()
            p.stdin.close()
            self.log.close()


class Command(Engine):
    """A program, started once for each piece of text. Its arguments are a list, and no shell ever sees them."""
    kind, parts = "command", ("command",)

    paid = property(lambda self: bool(self.entry.get("paid")))
    takes = property(lambda self: 2 if self.paid else 3)

    @classmethod
    def read(cls, name, command=(), paid=None, called="", **other):
        if not command:
            return None
        return called or os.path.splitext(os.path.basename(command[0]))[0], {"command": list(command), "folder": os.getcwd(), "paid": bool(paid)}

    def problem(self):
        return "" if self._program() else (f"There's no program {self.entry['command'][0]!r} on this computer (for the voice {self.name!r}). "
                                           "Install it, or choose another voice: ltk voices")

    def _program(self):
        at = self.entry["command"][0]
        return shutil.which(at) or shutil.which(os.path.join(self.entry.get("folder", ""), at))

    def speak(self, text, take):
        args, program = self.entry["command"], self._program()
        if not program:
            raise NoVoice(self.problem())
        spoken = any("{text}" in a for a in args)
        if spoken and program.lower().endswith((".bat", ".cmd")):
            raise NoVoice(f"{program} is a batch file, and Windows runs those in a shell, which could take the narration for commands. "
                          "Leave \"{text}\" out: then the program gets the text on its standard input")
        with tempfile.TemporaryDirectory(prefix="ltk-") as d:
            out = os.path.join(d, "a.wav")
            fill = {"{out}": out, "{text}": " " + text if text.startswith("-") else text}     # words, never an option
            run = [program, *(re.sub(r"\{out\}|\{text\}", lambda m: fill[m.group()], a) for a in args[1:])]
            try:
                r = subprocess.run(run, input=b"" if spoken else (text + "\n").encode(), capture_output=True, timeout=LINE,
                                   cwd=self.entry["folder"] if os.path.isdir(self.entry.get("folder", "")) else None)
            except subprocess.TimeoutExpired:
                raise NoVoice(f"{args[0]} took over {LINE // 60} minutes for one line") from None
            except OSError as e:
                raise NoVoice(f"{args[0]} doesn't start: {e.strerror}") from None
            said = "\n".join((r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-4:])
            if r.returncode:
                raise NoVoice(f"{args[0]} stopped with an error ({r.returncode}). It said:\n{said or 'nothing'}")
            if not any("{out}" in a for a in args):
                if not r.stdout:
                    raise NoVoice(f"{args[0]} sent no sound. If it writes a file, put \"{{out}}\" where the file's name goes")
                return sound(r.stdout), None
            if not os.path.exists(out) or not os.path.getsize(out):
                raise NoVoice(f"{args[0]} ran, but wrote nothing to the file it was given as {{out}}. It said:\n{said or 'nothing'}")
            return sound(out), None
