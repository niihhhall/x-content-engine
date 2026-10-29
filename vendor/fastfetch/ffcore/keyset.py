"""keys.json: fill-in-the-blank setup, check and repair. Never prints a key value.

    ff keys            ask for each key (Enter keeps the current one, '-' clears it)
    ff keys --check    is keys.json valid, and which keys are set (exit 1 if broken)
    ff keys --fix      rebuild a broken keys.json, keeping every key it can still read

All keys are optional. A lane whose key is blank is skipped; keyless lanes always work.
Environment variables with the same names override keys.json.
"""
import getpass
import json
import os
import re
import sys

from . import BASE
from .engines import LANES

PATH = os.path.join(BASE, "keys.json")
NAMES = tuple(dict.fromkeys(ln.key_name for ln in LANES if ln.key_name))
WHERE = {
    "FF_SERPER_KEY":   ("https://serper.dev", "Google results. 2,500 free searches, one time. No card."),
    "FF_PARALLEL_KEY": ("https://platform.parallel.ai", "About 5,000 free searches a month."),
    "FF_TAVILY_KEY":   ("https://app.tavily.com", "1,000 free searches a month. No card."),
    "FF_BRAVE_KEY":    ("https://api-dashboard.search.brave.com", "About 1,000 a month from $5 credit. Card needed."),
}
_PAIR = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*)"\s*:\s*"([^"\r\n]*)"')


def read(path=None):
    """-> (dict of name -> value, error text or ''). Missing file = empty, not an error."""
    path = path or PATH
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = f.read()
    except FileNotFoundError:
        return {}, ""
    except Exception as e:
        return {}, "cannot read keys.json: %s" % type(e).__name__
    if not raw.strip():
        return {}, ""
    try:
        data = json.loads(raw)
    except ValueError as e:
        return salvage(raw), "keys.json is broken: %s" % e
    if not isinstance(data, dict):
        return {}, "keys.json must be an object like {\"FF_TAVILY_KEY\": \"...\"}"
    return {str(k).upper(): str(v).strip() for k, v in data.items() if v is not None}, ""


def salvage(raw):
    """Keys still readable in a broken file (a missing comma, a stray brace...)."""
    return {k.upper(): v.strip() for k, v in _PAIR.findall(raw or "")}


def write(keys, path=None):
    """Atomic write: every known name present (blank when unset), extra names kept."""
    path = path or PATH
    out = {n: keys.get(n, "") for n in NAMES}
    out.update({k: v for k, v in keys.items() if k not in out})
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)                     # owner only (no effect on Windows ACLs)
    except OSError:
        pass


def _state(keys):
    return {n: ("set" if keys.get(n) else "blank") for n in NAMES}


def check():
    keys, err = read()
    env = [n for n in NAMES if os.environ.get(n, "").strip()]
    print("keys file : %s" % PATH)
    print("valid     : %s" % ("NO - " + err if err else ("yes" if os.path.exists(PATH) else "no file yet (all lanes keyless)")))
    for n, s in _state(keys).items():
        print("  %-16s %s%s" % (n, s, "  (environment overrides)" if n in env else ""))
    if err:
        print("fix it    : ff keys --fix")
    return 1 if err else 0


def fix():
    keys, err = read()
    if not err:
        print("keys.json is fine. Nothing changed.")
        return 0
    write(keys)
    print("Rebuilt keys.json. Kept: %s" % (", ".join(n for n in keys if keys[n]) or "none"))
    return 0


def wizard():
    keys, err = read()
    if err:
        print(err)
        print("Keeping every key that can still be read: %s" % (", ".join(k for k in keys if keys[k]) or "none"))
    if not sys.stdin or not sys.stdin.isatty():
        write(keys)
        print("No keyboard here: wrote %s with blanks. Run 'ff keys' later to fill them in." % PATH)
        return 0
    print("All keys are optional. Enter = keep, '-' = clear. Typing is hidden.\n")
    for n in NAMES:
        url, note = WHERE.get(n, ("", ""))
        print("%s  [%s]\n  %s  %s" % (n, "set" if keys.get(n) else "blank", url, note))
        v = getpass.getpass("  key: ").strip()
        if v == "-":
            keys[n] = ""
        elif v:
            keys[n] = v
    write(keys)
    print("\nSaved %s" % PATH)
    for n, s in _state(keys).items():
        print("  %-16s %s" % (n, s))
    return 0


def main(argv):
    if "--check" in argv:
        return check()
    if "--fix" in argv:
        return fix()
    return wizard()
