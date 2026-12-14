#!/usr/bin/env bash
# Install (or upgrade) cmdpanel for the current user. No root needed.
#
#   scripts/install.sh               install / upgrade
#   scripts/install.sh --no-desktop  skip the app menu entry
#
# What it creates:
#   ~/.local/share/cmdpanel/venv          Python environment with cmdpanel and its dependencies
#   ~/.local/share/cmdpanel/uninstall.sh  a copy of the uninstaller
#   ~/.local/bin/cmdpanel                 the `cmdpanel` command
#   ~/.local/share/applications/cmdpanel.desktop   app menu entry (Linux)
#   ~/.config/cmdpanel/commands.yaml      starter workspace (only if it does not exist)
#
# Remove everything again with scripts/uninstall.sh (add --purge to also delete your settings).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"  # repository root
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
VENV="$DATA/cmdpanel/venv"
BIN="$HOME/.local/bin"
STARTER="$CONFIG/cmdpanel/commands.yaml"
DESKTOP=1

for arg in "$@"; do
  case "$arg" in
    --no-desktop) DESKTOP=0 ;;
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
  VIRTUAL_ENV="$VENV" uv pip install -q --reinstall-package cmdpanel "$HERE"
else
  command -v python3 >/dev/null 2>&1 || die "python3 not found - install Python 3.10 or newer"
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "Python 3.10 or newer is required"
  if [ ! -x "$VENV/bin/python" ]; then
    say "Creating Python environment: $VENV"
    python3 -m venv "$VENV" || die "python3 -m venv failed - on Debian/Ubuntu install python3-venv, or install uv"
  fi
  say "Installing cmdpanel and its dependencies"
  "$VENV/bin/python" -m pip install -q --upgrade pip
  "$VENV/bin/python" -m pip install -q --force-reinstall --no-deps "$HERE"
  "$VENV/bin/python" -m pip install -q "$HERE"
fi

# Keep a copy of the uninstaller, so the cloned folder can be deleted.
cp "$HERE/scripts/uninstall.sh" "$DATA/cmdpanel/uninstall.sh"
chmod +x "$DATA/cmdpanel/uninstall.sh"

# --- Launcher ------------------------------------------------------------------
say "Installing the cmdpanel command: $BIN/cmdpanel"
mkdir -p "$BIN"
cat > "$BIN/cmdpanel" <<LAUNCHER
#!/usr/bin/env bash
# cmdpanel launcher - created by install.sh, removed by uninstall.sh
exec "$VENV/bin/cmdpanel" "\$@"
LAUNCHER
chmod +x "$BIN/cmdpanel"

# --- App menu entry (Linux desktops) -------------------------------------------
if [ "$DESKTOP" = 1 ] && [ "$(uname)" != "Darwin" ]; then
  say "Adding the app menu entry"
  mkdir -p "$DATA/applications"
  cat > "$DATA/applications/cmdpanel.desktop" <<DESKTOPFILE
[Desktop Entry]
Type=Application
Name=cmdpanel
Comment=Mouse-friendly command launcher
Exec=$BIN/cmdpanel
Icon=utilities-terminal
Terminal=true
Categories=Utility;System;
DESKTOPFILE
fi

# --- Starter workspace ---------------------------------------------------------
if [ ! -f "$STARTER" ]; then
  say "Creating your starter workspace: $STARTER"
  mkdir -p "$(dirname "$STARTER")"
  cp "$HERE/examples/starter.yaml" "$STARTER"
else
  say "Keeping your existing workspace: $STARTER"
fi

echo
"$BIN/cmdpanel" --version
case ":$PATH:" in
  *":$BIN:"*) echo "Done. Start it with: cmdpanel" ;;
  *) echo "Done. $BIN is not in your PATH - add it, or start cmdpanel with: $BIN/cmdpanel" ;;
esac
