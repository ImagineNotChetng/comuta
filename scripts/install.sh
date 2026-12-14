#!/usr/bin/env bash
# Install (or upgrade) comuta for the current user. No root needed.
#
#   scripts/install.sh   install / upgrade
#
# Like `pipx install` or `uv tool install`, it installs comuta from this folder
# into a Python environment of its own. What it creates:
#   ~/.local/share/comuta/venv          Python environment with comuta and its dependencies
#   ~/.local/share/comuta/uninstall.sh  a copy of the uninstaller
#   ~/.local/bin/comuta                 the `comuta` command
#
# Afterwards, `comuta --setup` adds the starter workspace and an app menu entry.
# Uninstall with scripts/uninstall.sh; `comuta --purge` first also deletes the menu entry and settings.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"  # repository root
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
VENV="$DATA/comuta/venv"
BIN="$HOME/.local/bin"

for arg in "$@"; do
  case "$arg" in
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

# --- Python environment --------------------------------------------------------
if command -v uv >/dev/null 2>&1; then
  say "Creating Python environment with uv: $VENV"
  [ -x "$VENV/bin/python" ] || uv venv -q "$VENV"
  VIRTUAL_ENV="$VENV" uv pip install -q --reinstall-package comuta "$HERE"
else
  command -v python3 >/dev/null 2>&1 || die "python3 not found - install Python 3.10 or newer"
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "Python 3.10 or newer is required"
  if [ ! -x "$VENV/bin/python" ]; then
    say "Creating Python environment: $VENV"
    python3 -m venv "$VENV" || die "python3 -m venv failed - on Debian/Ubuntu install python3-venv, or install uv"
  fi
  say "Installing comuta and its dependencies"
  "$VENV/bin/python" -m pip install -q --upgrade pip
  "$VENV/bin/python" -m pip install -q --force-reinstall --no-deps "$HERE"
  "$VENV/bin/python" -m pip install -q "$HERE"
fi

# Keep a copy of the uninstaller, so the cloned folder can be deleted.
cp "$HERE/scripts/uninstall.sh" "$DATA/comuta/uninstall.sh"
chmod +x "$DATA/comuta/uninstall.sh"

# --- Launcher ------------------------------------------------------------------
say "Installing the comuta command: $BIN/comuta"
mkdir -p "$BIN"
cat > "$BIN/comuta" <<LAUNCHER
#!/usr/bin/env bash
# comuta launcher - created by install.sh, removed by uninstall.sh
exec "$VENV/bin/comuta" "\$@"
LAUNCHER
chmod +x "$BIN/comuta"

echo
"$BIN/comuta" --version
case ":$PATH:" in
  *":$BIN:"*) CMD=comuta; echo "Done. Start it with: comuta" ;;
  *) CMD="$BIN/comuta"; echo "Done. $BIN is not in your PATH - add it, or start comuta with: $CMD" ;;
esac
echo "For a starter workspace and an app menu entry, run once: $CMD --setup"
