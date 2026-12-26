# Install LTK on Windows: a private Python in .venv, `ltk` as a command, and the skill for Claude Code, Codex, Cursor, Gemini CLI and others.
# Needs no LaTeX and no ffmpeg. Safe to re-run. Options: --no-skill, --no-voice.
#   powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { $uv = "$env:USERPROFILE\.local\bin\uv.exe" }
if (-not (Test-Path $uv)) {
    $env:UV_NO_MODIFY_PATH = "1"
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
}
if (-not (Test-Path .venv\Scripts\python.exe)) {
    & $uv venv -q -p 3.12 .venv
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
& $uv pip install -q -p .venv\Scripts\python.exe -e .
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$env:PYTHONUTF8 = "1"
& .venv\Scripts\python.exe tools\install.py @args
exit $LASTEXITCODE
