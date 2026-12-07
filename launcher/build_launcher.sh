#!/bin/bash
# Build launcher/ClassPulse.app and launcher/Stop ClassPulse.app with macOS's own osacompile
# (no extra software). Run again if the project folder is moved.
#
#   launcher/build_launcher.sh            build the two apps inside the project
#   launcher/build_launcher.sh --desktop  also put shortcuts (symbolic links) to them on the Desktop

set -eu
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
SRC="$ROOT/launcher/src"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

case "$ROOT" in *'"'*|*'\'*) echo "The project path contains a quote or backslash; please move it." >&2; exit 1 ;; esac

for name in "ClassPulse" "Stop ClassPulse"; do
  sed "s|__PROJECT_ROOT__|$ROOT|" "$SRC/$name.applescript" > "$TMP/$name.applescript"
  rm -rf "$ROOT/launcher/$name.app"
  osacompile -o "$ROOT/launcher/$name.app" "$TMP/$name.applescript"
  echo "built launcher/$name.app"
done

if [ "${1:-}" = "--desktop" ]; then
  for name in "ClassPulse" "Stop ClassPulse"; do
    link="$HOME/Desktop/$name.app"
    if [ -e "$link" ] && [ ! -L "$link" ]; then
      echo "Not replacing $link: it exists and is not a shortcut made by this script." >&2
      continue
    fi
    ln -sfn "$ROOT/launcher/$name.app" "$link"
    echo "Desktop shortcut: $link -> launcher/$name.app"
  done
fi
