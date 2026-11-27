#!/usr/bin/env bash
# Install the web research tools the travel skill relies on (web-search-mcp: search + fetch + transcripts).
# Used by ../install.sh --with-websearch, or on its own:
#   ./setup-websearch.sh            install + register in every app found
#   ./setup-websearch.sh --check    only report status
#   ./setup-websearch.sh --no-docker   skip SearXNG (search then uses DuckDuckGo only, which rate-limits)
# Needs: git, uv. Optional: Docker (for SearXNG, the self-hosted search backend).
set -euo pipefail
REPO_URL="${GTT_WEBSEARCH_REPO:-https://github.com/govinda610/web-search-mcp.git}"
DEST="${GTT_WEBSEARCH_DIR:-$HOME/.local/share/web-search-mcp}"
PORT="${GTT_WEBSEARCH_PORT:-8765}"
CHECK=0; DOCKER=1
for a in "$@"; do case "$a" in --check) CHECK=1 ;; --no-docker) DOCKER=0 ;; esac; done
say() { printf '%s\n' "$*"; }

if [ "$CHECK" = 1 ]; then
  if curl -s -m 3 -o /dev/null "http://127.0.0.1:$PORT/mcp"; then say "web-search MCP: running on :$PORT"
  else say "web-search MCP: not running (start: $DEST/.venv/bin/python $DEST/server.py, see launcher below)"; fi
  [ -f "$DEST/.env" ] && say "installed at $DEST (SEARXNG_URL=$(grep '^SEARXNG_URL' "$DEST/.env" | cut -d= -f2-))" || say "not installed"
  exit 0
fi

command -v git >/dev/null || { say "git is required"; exit 1; }
command -v uv  >/dev/null || { say "uv is required: https://docs.astral.sh/uv/"; exit 1; }

if [ ! -d "$DEST/.git" ]; then
  say "cloning web-search-mcp into $DEST"
  mkdir -p "$(dirname "$DEST")"
  git clone --depth 1 "$REPO_URL" "$DEST"
fi
cd "$DEST"
say "installing Python dependencies (uv sync)"
uv sync --quiet
if [ ! -f .env ]; then
  cp .env.example .env
  sed -i.bak "s#^SEARXNG_URL=.*#SEARXNG_URL=http://127.0.0.1:8888#" .env && rm -f .env.bak
  # only the tools a trip needs: keeps every agent's context small
  grep -q '^MCP_TOOLS=' .env && sed -i.bak "s#^MCP_TOOLS=.*#MCP_TOOLS=search,read,social,images,live#" .env && rm -f .env.bak
  say "wrote $DEST/.env (no keys needed; optional ones are documented inside)"
fi

if [ "$DOCKER" = 1 ]; then
  if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
    [ -f deploy/searxng/settings.yml ] || cp deploy/searxng/settings.yml.example deploy/searxng/settings.yml
    say "starting SearXNG (self-hosted search backend) on 127.0.0.1:8888"
    docker compose -f deploy/docker-compose.yml up -d searxng >/dev/null 2>&1 || say "  SearXNG did not start; search will fall back to DuckDuckGo"
  else
    say "Docker not available: SearXNG skipped; search uses DuckDuckGo (rate-limited). Install Docker and re-run for full search."
  fi
fi

# launcher: one command that starts (or reuses) the shared HTTP instance
BIN="$HOME/.local/bin/web-search-mcp"
mkdir -p "$HOME/.local/bin"
cat > "$BIN" <<EOF
#!/usr/bin/env bash
# Starts the web-search MCP server on http://127.0.0.1:$PORT/mcp if it isn't already up, then returns.
set -euo pipefail
if curl -s -m 2 -o /dev/null "http://127.0.0.1:$PORT/mcp"; then echo "web-search MCP already running on :$PORT"; exit 0; fi
cd "$DEST"
MCP_TRANSPORT=http nohup .venv/bin/python server.py >> "$DEST/state/server.log" 2>&1 &
for i in \$(seq 1 40); do curl -s -m 1 -o /dev/null "http://127.0.0.1:$PORT/mcp" && { echo "web-search MCP running on :$PORT"; exit 0; }; sleep 0.5; done
echo "web-search MCP failed to start; see $DEST/state/server.log"; exit 1
EOF
chmod +x "$BIN"
mkdir -p state
"$BIN" || true

# tell gtt's own scripts to borrow it when a site blocks them
if command -v gtt >/dev/null; then gtt config set fetch_mcp "http://127.0.0.1:$PORT/mcp" >/dev/null && say "gtt: fetch relay -> http://127.0.0.1:$PORT/mcp"; fi
say "done. Start it after a reboot with: web-search-mcp   (status: $(basename "$0") --check)"
