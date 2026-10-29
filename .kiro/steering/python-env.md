# Python environment: always use .venv

This project has its own Python in `.venv` (gitignored). Its packages come from
`requirements.txt` and never touch the shared Python, which other projects use
(for example `signal-harvester` needs older `httpx` and `python-dateutil`).

## Rules

- Run every Python command for this project with `.venv\Scripts\python` (Windows), or
  activate it first in PowerShell: `.\.venv\Scripts\Activate.ps1`. On macOS/Linux use
  `.venv/bin/python` or `source .venv/bin/activate`.
- Install packages only into `.venv`: `.venv\Scripts\python -m pip install -r requirements.txt`.
  Never run a bare `pip install` or `python -m pip install` with the shared Python.
- Tests on Windows (PowerShell): `$env:PYTHONPATH="src"; .venv\Scripts\python -m pytest -q tests -p no:asyncio`.
- Tests on macOS/Linux: `PYTHONPATH=src .venv/bin/python -m pytest -q tests -p no:asyncio`.
- fastfetch runs with the same Python as its caller, so calling it through
  `engine.research.fastfetch` from `.venv` keeps it inside `.venv` too.
- If `.venv` is missing, recreate it: `python -m venv .venv`, then install `requirements.txt`.
- When you give Nihal a command to paste, start it with `cd` to this folder and use `.venv\Scripts\python`.
