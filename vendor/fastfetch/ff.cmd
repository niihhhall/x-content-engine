@echo off
rem ff - fast web research. Uses this folder's venv (Chrome-like TLS) if present.
if exist "%~dp0venv\Scripts\python.exe" (
  "%~dp0venv\Scripts\python.exe" -X utf8 "%~dp0ff.py" %*
) else (
  python -X utf8 "%~dp0ff.py" %*
)
