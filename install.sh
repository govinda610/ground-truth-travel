#!/usr/bin/env bash
# Install ground-truth-travel for every agent app on this machine by symlinking one folder.
#   ./install.sh            link into Claude Code, Codex/Pi (~/.agents), Antigravity (app, IDE, CLI), and gtt onto PATH
#   ./install.sh --dry-run  show what would happen
#   ./install.sh --zip      also build dist/ground-truth-travel.zip for Claude desktop / claude.ai upload
#   ./install.sh --uninstall remove the links this script made (never touches real folders)
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
SKILL="$REPO/ground-truth-travel"
NAME="ground-truth-travel"
DRY=0; ZIP=0; UNINSTALL=0
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;; --zip) ZIP=1 ;; --uninstall) UNINSTALL=1 ;;
    *) echo "unknown option $a"; exit 2 ;;
  esac
done
TARGETS=(
  "$HOME/.claude/skills"                 # Claude Code
  "$HOME/.agents/skills"                 # Codex, Pi, other Agent Skills hosts
  "$HOME/.gemini/antigravity/skills"     # Antigravity app / IDE
  "$HOME/.gemini/antigravity-cli/skills" # Antigravity CLI
  "$HOME/.gemini/skills"                 # shared Gemini/Antigravity location
)
do_cmd() { if [ "$DRY" = 1 ]; then echo "would: $*"; else "$@"; fi; }

for dir in "${TARGETS[@]}"; do
  link="$dir/$NAME"
  if [ "$UNINSTALL" = 1 ]; then
    if [ -L "$link" ] && [ "$(readlink "$link")" = "$SKILL" ]; then do_cmd rm "$link"; echo "removed $link"; fi
    continue
  fi
  case "$dir" in
    "$HOME/.gemini/"*) [ -d "$HOME/.gemini" ] || { echo "skip $dir (no ~/.gemini: Antigravity not installed)"; continue; } ;;
  esac
  if [ -e "$link" ] && [ ! -L "$link" ]; then
    echo "skip $link: a real folder is there (move it away to install)"; continue
  fi
  do_cmd mkdir -p "$dir"
  do_cmd ln -sfn "$SKILL" "$link"
  [ "$DRY" = 1 ] || echo "linked $link"
done

BIN="$HOME/.local/bin/gtt"
if [ "$UNINSTALL" = 1 ]; then
  if [ -L "$BIN" ]; then do_cmd rm "$BIN"; echo "removed $BIN"; fi
else
  do_cmd mkdir -p "$HOME/.local/bin"
  do_cmd ln -sfn "$SKILL/bin/gtt" "$BIN"
  [ "$DRY" = 1 ] || echo "linked $BIN (make sure ~/.local/bin is on PATH)"
fi

if [ "$ZIP" = 1 ] && [ "$UNINSTALL" = 0 ]; then
  do_cmd mkdir -p "$REPO/dist"
  do_cmd rm -f "$REPO/dist/$NAME.zip"
  (cd "$REPO" && do_cmd zip -qr "dist/$NAME.zip" "$NAME" -x '*/__pycache__/*' '*.pyc' '*/.DS_Store')
  [ "$DRY" = 1 ] || echo "built dist/$NAME.zip (upload in Claude: Customize > Skills)"
fi
[ "$UNINSTALL" = 1 ] || echo "next: $SKILL/bin/gtt doctor"
