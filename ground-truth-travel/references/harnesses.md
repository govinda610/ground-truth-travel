# Installing in each app

The skill is one folder (`SKILL.md` + `bin/` + `gtt/` + `references/` + `catalog/`). `install.sh` in the repo
symlinks it into every location below; or copy the folder yourself.

```bash
./install.sh                    # skill links + gtt on PATH
./install.sh --with-websearch   # + web-search-mcp installed and registered in every app below (no keys)
./install.sh --with-gtt-mcp     # + gtt as an MCP server in every app below (for apps without a shell)
./install.sh --zip              # + dist/ground-truth-travel.zip for Claude desktop
./install.sh --uninstall
```

`--with-websearch` clones and starts [web-search-mcp](https://github.com/govinda610/web-search-mcp) on
`http://127.0.0.1:8765/mcp` with only the travel-relevant tools exposed (`MCP_TOOLS=search,read,social,images,live`),
registers that URL in each app's MCP config, and points gtt's fetch relay at it. After a reboot start it with
`web-search-mcp` (in `~/.local/bin`); `./setup-websearch.sh --check` reports status.

| App | Skill folder | Scripts reach the web? | Tools |
| --- | --- | --- | --- |
| Claude Code | `~/.claude/skills/ground-truth-travel` | yes | shell: `bin/gtt ...` |
| Codex CLI / app | `~/.agents/skills/ground-truth-travel` | yes (if sandbox network is allowed) | shell, or MCP |
| Pi | `~/.agents/skills/ground-truth-travel` | yes | shell |
| Antigravity app / IDE | `~/.gemini/antigravity/skills/` (also workspace `.agents/skills/`) | yes | shell, or MCP |
| Antigravity CLI (agy) | `~/.gemini/antigravity-cli/skills/`, `~/.gemini/skills/` | yes | shell |
| Claude desktop / claude.ai | upload `dist/ground-truth-travel.zip` (Customize > Skills; needs code execution) | **no**: cloud sandbox | pure calculators only; add the local MCP for the rest |

Antigravity's documented global paths differ between products; `install.sh` links all three.

## MCP server (for apps without a shell, or to give the desktop apps the web-facing tools)

Command: `<skill>/bin/gtt mcp` (stdio, one tool `gtt`, standard library only).

- **Claude desktop**: `~/Library/Application Support/Claude/claude_desktop_config.json`
  `{"mcpServers": {"gtt": {"command": "/abs/path/ground-truth-travel/bin/gtt", "args": ["mcp"]}}}`
- **Claude Code**: `claude mcp add gtt -- /abs/path/ground-truth-travel/bin/gtt mcp` (usually unnecessary: it has a shell)
- **Codex**: `~/.codex/config.toml`
  ```toml
  [mcp_servers.gtt]
  command = "/abs/path/ground-truth-travel/bin/gtt"
  args = ["mcp"]
  ```
- **Antigravity** (app, IDE, CLI share it): `~/.gemini/config/mcp_config.json`, same `mcpServers` shape as Claude desktop.
- **Pi**: `~/.pi/agent/mcp.json`, same shape.

Pass API keys through the server's `env` block or the keychain variables (`GTT_ROUTES_KEYCHAIN`, `GTT_PLACES_KEYCHAIN`).

## Optional MCP servers worth adding

- Google Maps agent tools: `https://mapstools.googleapis.com/mcp` with header `X-Goog-Api-Key` (places, routes,
  weather; no stop optimisation).
- Gmail / Calendar: `https://gmailmcp.googleapis.com/mcp/v1`, `https://calendarmcp.googleapis.com/mcp/v1`
  (agent-marked OAuth client; see tools-and-setup.md).
- Chrome DevTools: `npx -y chrome-devtools-mcp@latest --autoConnect` (browser fallback).
- Flights: `fli-mcp` from `pipx install flights` (gtt already wraps the CLI).

Add only what the trip needs: every server's tool list costs context on every turn.
