"""'How it works' diagram for the README (light and dark SVG). python3 -I docs/make_diagram.py"""
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent / "images"
MODES = {
    "light": {"bg": "#fcfcfb", "card": "#ffffff", "line": "#d9d7d0", "text": "#0b0b0b", "muted": "#52514e", "accent": "#2a78d6", "chip": "#eef4fc"},
    "dark": {"bg": "#1a1a19", "card": "#242422", "line": "#3a3a37", "text": "#f0efec", "muted": "#c3c2b7", "accent": "#3987e5", "chip": "#1f2b3a"},
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
STEPS = [
    ("1  Intake", ["Your memory: home, diet,", "priorities, where you've been", "Adds what's everyday", "for your home region"],
     ["profile merge"]),
    ("2  Shortlist", ["Mainstream baseline vs", "local, first-hand sources", "Downsides, your dates,", "closures, booking windows"],
     ["sources", "dates", "season"]),
    ("3  Check", ["Every place exists and is open", "Verified-stay reviews", "Real drive times, moon,", "weather, live prices"],
     ["verify", "reviews", "route", "sky", "hotels", "fx"]),
    ("4  Assemble", ["Two whole-trip skeletons", "Plan checker: meals, transfers,", "hours, filler nights, budget", "Landed cost in your currency"],
     ["check", "cost"]),
    ("5  Present", ["One decisive pick, per-day table", "Every claim graded A-D", "What could disappoint you", "The case against the plan"],
     ["picker", "trip"]),
]
W, H = 1200, 400
CW, CH, GAP, TOP = 216, 250, 15, 96


def svg(mode: str) -> str:
    c = MODES[mode]
    parts = [f'<rect width="{W}" height="{H}" rx="12" fill="{c["bg"]}"/>',
             f'<text x="24" y="38" font-size="19" font-weight="700" fill="{c["text"]}">How it works</text>',
             f'<text x="24" y="62" font-size="13" fill="{c["muted"]}">The agent follows SKILL.md (rules + workflow) and calls gtt '
             f'(36 commands, JSON out) to check instead of guessing.</text>']
    x = 24
    for i, (title, lines, cmds) in enumerate(STEPS):
        parts.append(f'<rect x="{x}" y="{TOP}" width="{CW}" height="{CH}" rx="10" fill="{c["card"]}" stroke="{c["line"]}"/>')
        parts.append(f'<rect x="{x}" y="{TOP}" width="{CW}" height="4" rx="2" fill="{c["accent"]}"/>')
        parts.append(f'<text x="{x + 16}" y="{TOP + 34}" font-size="16" font-weight="700" fill="{c["text"]}">{escape(title)}</text>')
        for j, line in enumerate(lines):
            parts.append(f'<text x="{x + 16}" y="{TOP + 64 + j * 21}" font-size="12.5" fill="{c["muted"]}">{escape(line)}</text>')
        cx, cy = x + 16, TOP + CH - 66
        for cmd in cmds:
            w = 9 + 7.4 * len(cmd)
            if cx + w > x + CW - 12:
                cx, cy = x + 16, cy + 28
            parts.append(f'<rect x="{cx}" y="{cy}" width="{w}" height="22" rx="11" fill="{c["chip"]}"/>')
            parts.append(f'<text x="{cx + w / 2}" y="{cy + 15}" font-size="11.5" text-anchor="middle" '
                         f'font-family="ui-monospace, Menlo, monospace" fill="{c["accent"]}">{escape(cmd)}</text>')
            cx += w + 6
        if i < len(STEPS) - 1:
            ax = x + CW + 2
            parts.append(f'<path d="M{ax},{TOP + CH / 2} h{GAP - 6}" stroke="{c["muted"]}" stroke-width="1.6"/>'
                         f'<path d="M{ax + GAP - 6},{TOP + CH / 2 - 4} l5,4 l-5,4 z" fill="{c["muted"]}"/>')
        x += CW + GAP + 2
    parts.append(f'<text x="24" y="{H - 22}" font-size="12" fill="{c["muted"]}">Free fallbacks for everything (OpenStreetMap, '
                 f'OSRM, Open-Meteo). Read only: never books, pays or sends messages.</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}" '
            f'role="img" aria-label="How it works: intake, shortlist, check, assemble, present">{"".join(parts)}</svg>')


if __name__ == "__main__":
    for m in MODES:
        (OUT / f"how-it-works-{m}.svg").write_text(svg(m))
        print(OUT / f"how-it-works-{m}.svg")
