"""The last part of installing, the same on every system: the `ltk` command, the skill for Claude Code, and a look at whether drawing and the voice work.
install.sh and install.ps1 run this with the project's own Python. Safe to run again. --no-skill leaves Claude Code alone."""
import os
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


def skill():
    to = Path.home() / ".claude" / "skills" / "ltk"
    if to.is_symlink():
        to.unlink()
    elif to.exists():
        shutil.rmtree(to)       # this folder is a copy of the one here, and nothing else
    shutil.copytree(ROOT / "plugin" / "skills" / "ltk", to)
    print("skill   ->", to)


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
