#!/usr/bin/env bash
# Install ground-truth-travel for every agent app on this machine by symlinking one folder.
#   ./install.sh            link into Claude Code, Codex/Pi (~/.agents), Antigravity (app, IDE, CLI), and gtt onto PATH
#   ./install.sh --dry-run  show what would happen
#   ./install.sh --zip      also build dist/ground-truth-travel.zip for Claude desktop / claude.ai upload
#   ./install.sh --with-websearch   also install the web research tools (search + fetch) and register them in every app
#   ./install.sh --with-gtt-mcp     also register gtt itself as an MCP server (for apps without a shell)
#   ./install.sh --uninstall remove the links this script made (never touches real folders)
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
SKILL="$REPO/ground-truth-travel"
NAME="ground-truth-travel"
DRY=0; ZIP=0; UNINSTALL=0; WEB=0; GTTMCP=0
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;; --zip) ZIP=1 ;; --uninstall) UNINSTALL=1 ;;
    --with-websearch) WEB=1 ;; --with-gtt-mcp) GTTMCP=1 ;;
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

# ---- MCP servers: gtt (the toolkit) and web-search (search + fetch), registered per app
json_set() {  # json_set FILE '.mcpServers.gtt' '{"command":"..."}'
  python3 -I - "$1" "$2" "$3" <<'PY'
import json, sys
from pathlib import Path
path, pointer, value = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
try:
    data = json.loads(Path(path).read_text())
except (OSError, ValueError):
    data = {}
node = data
parts = pointer.strip(".").split(".")
for k in parts[:-1]:
    node = node.setdefault(k, {})
node[parts[-1]] = value
Path(path).parent.mkdir(parents=True, exist_ok=True)
Path(path).write_text(json.dumps(data, indent=2) + "\n")
PY
}
GTT_ABS="$SKILL/bin/gtt"
GTT_MCP_JSON="{\"command\": \"$GTT_ABS\", \"args\": [\"mcp\"]}"
WS_JSON="{\"url\": \"http://127.0.0.1:${GTT_WEBSEARCH_PORT:-8765}/mcp\"}"
register_mcp() {
  local which="$1" entry="$2" where="$3"
  case "$which" in
    claude-code) if [ "$DRY" = 1 ]; then echo "would: claude mcp add --scope user $entry"; else claude mcp add --scope user "$entry" >/dev/null 2>&1 && echo "registered $entry (Claude Code)" || echo "could not register $entry in Claude Code (is 'claude' installed?)"; fi ;;
    *) if [ "$DRY" = 1 ]; then echo "would: add $entry to $where"; else json_set "$where" ".mcpServers.$entry" "$(eval echo \$$entry_JSON)" && echo "registered $entry ($where)"; fi ;;
  esac
}
unregister_mcp() {
  local which="$1" entry="$2" where="$3"
  case "$which" in
    claude-code) [ "$DRY" = 1 ] && echo "would: claude mcp remove --scope user $entry" || claude mcp remove --scope user "$entry" >/dev/null 2>&1 || true ;;
    *) [ -f "$where" ] && python3 -I -c "import json,sys;from pathlib import Path;p=Path(sys.argv[1]);d=json.loads(p.read_text());d.get('mcpServers',{}).pop(sys.argv[2],None);p.write_text(json.dumps(d,indent=2)+'\n')" "$where" "$entry" 2>/dev/null && echo "removed $entry ($where)" || true ;;
  esac
}
if [ "$UNINSTALL" = 1 ]; then
  for pair in "pi:gtt:$HOME/.pi/agent/mcp.json" "codex:gtt:$HOME/.codex/mcp.json" "claude-desktop:gtt:$HOME/Library/Application Support/Claude/claude_desktop_config.json" "antigravity:gtt:$HOME/.gemini/config/mcp_config.json" \
              "pi:web-search:$HOME/.pi/agent/mcp.json" "codex:web-search:$HOME/.codex/mcp.json" "claude-desktop:web-search:$HOME/Library/Application Support/Claude/claude_desktop_config.json" "antigravity:web-search:$HOME/.gemini/config/mcp_config.json"; do
    unregister_mcp "${pair%%:*}" "$(echo "$pair" | cut -d: -f2)" "${pair#*:*:}"
  done
  unregister_mcp claude-code gtt ""
  unregister_mcp claude-code web-search ""
  exit 0
fi
if [ "$GTTMCP" = 1 ]; then
  for pair in "pi:$HOME/.pi/agent/mcp.json" "codex:$HOME/.codex/mcp.json" "claude-desktop:$HOME/Library/Application Support/Claude/claude_desktop_config.json" "antigravity:$HOME/.gemini/config/mcp_config.json"; do
    [ -d "$(dirname "${pair#*:}")" ] || { echo "skip ${pair%%:*} (not installed)"; continue; }
    register_mcp "${pair%%:*}" gtt "${pair#*:}"
  done
  register_mcp claude-code gtt ""
fi
if [ "$WEB" = 1 ]; then
  [ "$DRY" = 1 ] && echo "would: run setup-websearch.sh (clone web-search-mcp, uv sync, SearXNG via Docker)" || ./setup-websearch.sh
  for pair in "pi:$HOME/.pi/agent/mcp.json" "codex:$HOME/.codex/mcp.json" "claude-desktop:$HOME/Library/Application Support/Claude/claude_desktop_config.json" "antigravity:$HOME/.gemini/config/mcp_config.json"; do
    [ -d "$(dirname "${pair#*:}")" ] || { echo "skip ${pair%%:*} (not installed)"; continue; }
    register_mcp "${pair%%:*}" web-search "${pair#*:}"
  done
  register_mcp claude-code web-search ""
  echo "web-search: the apps pick it up on their next session. If search is slow, SearXNG needs Docker (see setup-websearch.sh)."
fi

if [ "$ZIP" = 1 ] && [ "$UNINSTALL" = 0 ]; then
  do_cmd mkdir -p "$REPO/dist"
  do_cmd rm -f "$REPO/dist/$NAME.zip"
  (cd "$REPO" && do_cmd zip -qr "dist/$NAME.zip" "$NAME" -x '*/__pycache__/*' '*.pyc' '*/.DS_Store')
  [ "$DRY" = 1 ] || echo "built dist/$NAME.zip (upload in Claude: Customize > Skills)"
fi
[ "$UNINSTALL" = 1 ] || echo "next: $SKILL/bin/gtt doctor"
