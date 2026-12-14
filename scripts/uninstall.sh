#!/usr/bin/env bash
# Remove comuta installed by install.sh, like `pipx uninstall comuta` does for pipx.
#
#   scripts/uninstall.sh        remove the program and the comuta command
#   scripts/uninstall.sh --yes  the same, without the confirmation question
#
# Your workspaces, settings and the app menu entry stay. To delete those too, run
# `comuta --purge` first, while comuta is still installed.
set -euo pipefail

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin/comuta"
YES=0

for arg in "$@"; do
  case "$arg" in
    --purge) echo "--purge moved into comuta: run 'comuta --purge' first, then scripts/uninstall.sh" >&2; exit 2 ;;
    --yes|-y) YES=1 ;;
    -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

targets=("$DATA/comuta")
# Only remove the launcher if install.sh created it.
if [ -f "$BIN" ] && grep -q "created by install.sh" "$BIN" 2>/dev/null; then
  targets+=("$BIN")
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
echo "Your workspaces, settings and app menu entry were kept. Reinstall to use them again."
