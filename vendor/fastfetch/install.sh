#!/bin/sh
# ff installer for macOS and Linux.   Run from the ff folder:
#
#     sh install.sh [--no-keys] [--no-link] [--skip-tests] [--uninstall]
#
# Safe to run again: it never overwrites keys.json and only adds what is missing.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE"
NOKEYS=0 NOLINK=0 SKIPTESTS=0 UNINSTALL=0
for a in "$@"; do
  case "$a" in
    --no-keys) NOKEYS=1 ;; --no-link) NOLINK=1 ;; --skip-tests) SKIPTESTS=1 ;; --uninstall) UNINSTALL=1 ;;
    *) echo "unknown option: $a"; exit 2 ;;
  esac
done
BIN="${XDG_BIN_HOME:-$HOME/.local/bin}"
step() { printf '\n== %s\n' "$1"; }
die()  { printf 'ERROR: %s\n' "$1" >&2; exit 1; }

if [ "$UNINSTALL" = 1 ]; then
  step "Uninstall"
  if [ -f "$BIN/ff" ] && grep -q "$HERE/ff.py" "$BIN/ff" 2>/dev/null; then rm -f "$BIN/ff"; echo "Removed $BIN/ff"; fi
  if [ -d "$HERE/venv" ]; then "$HERE/venv/bin/python" -X utf8 "$HERE/ff.py" stop >/dev/null 2>&1 || true; rm -rf "$HERE/venv"; echo "Deleted venv/"; fi
  echo "keys.json, run/ and cache/ were kept. Delete the folder to remove everything."
  exit 0
fi

step "1/5 Python 3.10 or newer"
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || die "Python 3.10+ not found. Install it (https://www.python.org/downloads/), then run this again."
echo "Using: $PY ($("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])'))"

step "2/5 Private Python folder (venv)"
[ -x "$HERE/venv/bin/python" ] || "$PY" -m venv "$HERE/venv" || die "Could not create venv (on Debian/Ubuntu: sudo apt install python3-venv)."
VPY="$HERE/venv/bin/python"
"$VPY" -m pip install --disable-pip-version-check -q --upgrade pip
"$VPY" -m pip install --disable-pip-version-check -q -r "$HERE/requirements-lock.txt" || die "Package install failed. Check your internet connection and run this again."
echo "Packages installed."

step "3/5 Keys (all optional)"
if [ ! -f "$HERE/keys.json" ]; then cp "$HERE/keys.example.json" "$HERE/keys.json"; chmod 600 "$HERE/keys.json"; echo "Made keys.json with blank values."; fi
if [ "$NOKEYS" = 1 ]; then echo "Skipped. Fill them in later with: ff keys"; else "$VPY" -X utf8 "$HERE/ff.py" keys; fi

step "4/5 The 'ff' command"
chmod +x "$HERE/ff"
if [ "$NOLINK" = 1 ]; then echo "Skipped. Run it as: $HERE/ff"
else
  mkdir -p "$BIN"
  printf '#!/bin/sh\nexec "%s" -X utf8 "%s" "$@"\n' "$VPY" "$HERE/ff.py" > "$BIN/ff"
  chmod +x "$BIN/ff"
  echo "Installed $BIN/ff"
  case ":$PATH:" in *":$BIN:"*) ;; *) echo "Add this line to your ~/.profile (or ~/.zshrc), then open a new terminal:"; echo "  export PATH=\"$BIN:\$PATH\"" ;; esac
fi

step "5/5 Check"
"$VPY" -X utf8 "$HERE/ff.py" doctor || true
if [ "$SKIPTESTS" = 0 ]; then
  echo; echo "Running offline self-tests (about 20 s)..."
  "$VPY" -X utf8 "$HERE/ff.py" test 2>&1 | tail -n 2
  "$VPY" -X utf8 "$HERE/ff.py" test >/dev/null 2>&1 || die "Self-tests failed. Run '$HERE/ff test' and report the output."
fi
printf '\nDone. Try:  ff research "usability testing methods"\n'
