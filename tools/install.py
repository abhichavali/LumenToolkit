"""The last part of installing, the same on every system: the `ltk` command, the skill for coding agents, and a look at whether drawing and the voice work.
install.sh and install.ps1 run this with the project's own Python. Safe to run again. --no-skill leaves the agents alone."""
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WINDOWS = sys.platform == "win32"


def command():
    """`ltk` in ~/.local/bin, where uv and Claude Code live too."""
    there = Path.home() / ".local" / "bin"
    there.mkdir(parents=True, exist_ok=True)
    if WINDOWS:     # the launcher knows its Python by its full path, so a copy works, also from Git Bash
        new = there / "ltk.exe"
        shutil.copy2(ROOT / ".venv" / "Scripts" / "ltk.exe", new)
    else:
        new = there / "ltk"
        new.unlink(missing_ok=True)
        new.symlink_to(ROOT / ".venv" / "bin" / "ltk")
    print("command ->", new)
    if str(there) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f"  Add {there} to your PATH" + (': [Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path", "User") + '
                                              f'";{there}", "User")' if WINDOWS else f': export PATH="{there}:$PATH" in your shell\'s startup file'))


AGENTS = {".claude": "Claude Code", ".agents": "Codex, Cursor, Gemini CLI and others"}      # folders in the home folder, and who looks there


def skill():
    for folder, who in AGENTS.items():
        to = Path.home() / folder / "skills" / "ltk"
        if to.is_symlink():
            to.unlink()
        elif to.exists():
            guide = to / "SKILL.md"
            ours = "\nname: ltk\n" in guide.read_text(encoding="utf-8") if guide.exists() else not any(to.iterdir())
            if not ours:
                print(f"skill   -> {to} holds something else, so it stays as it is. Move it away and run this again")
                continue
            shutil.rmtree(to)       # an earlier copy of the one here
        shutil.copytree(ROOT / "plugin" / "skills" / "ltk", to)
        if folder != ".claude":     # Claude Code shows this line while you type. It isn't in the common format, and Codex's own check refuses it
            guide, text = to / "SKILL.md", (to / "SKILL.md").read_text(encoding="utf-8")
            guide.write_text(re.sub(r"(?m)^argument-hint:.*\n", "", text, count=1), encoding="utf-8", newline="\n")
        print(f"skill   -> {to}  ({who})")


def drawing():
    from ltk.render import gl
    try:
        print("drawing -> OpenGL on", gl().ctx.info["GL_RENDERER"])
    except Exception as e:  # noqa: BLE001 - a missing library, a missing driver: whatever it is, say it and go on
        print("drawing -> NOT READY.", e)


if __name__ == "__main__":
    command()
    if "--no-skill" not in sys.argv:
        skill()
    drawing()
    if "--no-voice" not in sys.argv:
        from ltk.cli import main
        main(["voices", "setup", "--quiet"])      # downloads the voice the first time; says so if it can't, and never fails
