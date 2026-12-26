#!/bin/bash
# Install LTK on macOS or Linux: a private Python in .venv, `ltk` on your PATH, and the skill for Claude Code, Codex, Cursor, Gemini CLI and others.
# Needs no LaTeX and no ffmpeg. Safe to re-run. Options: --no-skill, --no-voice.
set -euo pipefail
cd "$(dirname "$0")"
UV=$(command -v uv || echo ~/.local/bin/uv)
[ -x "$UV" ] || { curl -LsSf https://astral.sh/uv/install.sh | UV_NO_MODIFY_PATH=1 sh; UV=~/.local/bin/uv; }
[ -x .venv/bin/python ] || "$UV" venv -q -p 3.12 .venv
"$UV" pip install -q -p .venv/bin/python -e .
.venv/bin/python tools/install.py "$@"
