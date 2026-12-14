#!/usr/bin/env bash
# Remove comuta installed by install.sh.
#
#   scripts/uninstall.sh          remove the program, like `pipx uninstall comuta`
#   scripts/uninstall.sh --purge  also delete everything comuta created: the app menu
#                             entry, ~/.config/comuta (starter workspace, trust
#                             decisions), ~/.local/state/comuta (recent workspaces)
#                             and ~/.cache/comuta (logs)
#   add --yes to skip the confirmation question
#
# Workspace files you keep in your own folders (for example a project's comuta.yaml)
# are never touched.
set -euo pipefail

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}"
BIN="$HOME/.local/bin/comuta"
PURGE=0
YES=0

for arg in "$@"; do
  case "$arg" in
    --purge) PURGE=1 ;;
    --yes|-y) YES=1 ;;
    -h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

targets=("$DATA/comuta")
# Only remove the launcher if install.sh created it.
if [ -f "$BIN" ] && grep -q "created by install.sh" "$BIN" 2>/dev/null; then
  targets+=("$BIN")
fi
if [ "$PURGE" = 1 ]; then
  targets+=("$DATA/applications/comuta.desktop" "$CONFIG/comuta" "$STATE/comuta" "$CACHE/comuta")
fi

existing=()
for t in "${targets[@]}"; do [ -e "$t" ] && existing+=("$t"); done
if [ "${#existing[@]}" = 0 ]; then
  echo "Nothing to remove - comuta is not installed by install.sh."
  exit 0
fi

echo "This removes:"
printf '  %s\n' "${existing[@]}"
if [ "$YES" = 0 ]; then
  read -rp "Continue? [y/N] " answer
  case "$answer" in y|Y|yes|YES) ;; *) echo "Cancelled."; exit 1 ;; esac
fi
rm -rf -- "${existing[@]}"
echo "comuta removed."
[ "$PURGE" = 1 ] || echo "Your workspaces, settings and app menu entry were kept (use --purge to delete them)."
