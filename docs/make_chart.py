"""Results chart for the README: paired horizontal bars (without vs with the skill), light and dark SVGs.

    python3 -I docs/make_chart.py      # reads evals/results.json (from evals/report.py)

Palette: categorical slots 1-2 of the dataviz reference palette, validated for both modes (CVD and contrast pass).
Static image on GitHub, so values are direct-labelled; the full table is in evals/RESULTS.md.
"""
import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "evals" / "results.json").read_text())
MODES = {
    "light": {"surface": "#fcfcfb", "text": "#0b0b0b", "muted": "#52514e", "grid": "#e4e3df", "base": "#eb6834", "skill": "#2a78d6"},
    "dark": {"surface": "#1a1a19", "text": "#f0efec", "muted": "#c3c2b7", "grid": "#3a3a37", "base": "#d95926", "skill": "#3987e5"},
}
W, LABEL_W, RIGHT = 1000, 350, 70
PLOT_W = W - LABEL_W - RIGHT - 24
BAR_H, GAP, ROW_GAP = 11, 2, 16
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def pct(pair):
    a, b = pair
    return 100 * a / b if b else None


def bar(x0, y, w, color):
    """Bar with a 4px rounded data end, square at the baseline."""
    if w <= 0:
        return ""
    r = min(4, w)
    return (f'<path d="M{x0},{y} h{w - r} a{r},{r} 0 0 1 {r},{r} v{BAR_H - 2 * r} a{r},{r} 0 0 1 -{r},{r} h-{w - r} z" '
            f'fill="{color}"/>')


def svg(mode: str) -> str:
    c = MODES[mode]
    x0 = LABEL_W + 12
    parts, y = [], 92
    notes = DATA.get("overall_notes", {})
    sections = [("Overall", DATA["overall"]), ("By failure type (from the judged answers)", DATA["dims"])]
    body = []
    for title, rows in sections:
        body.append(f'<text x="24" y="{y}" font-size="15" font-weight="600" fill="{c["text"]}">{title}</text>')
        y += 14
        for name, (base, skill) in rows.items():
            pb, ps = pct(base), pct(skill)
            if pb is None and ps is None:
                continue
            row_h = 2 * BAR_H + GAP
            if name in notes:
                row_h = 2 * BAR_H + GAP + 10
                body.append(f'<text x="{LABEL_W}" y="{y + 12}" font-size="13" font-weight="600" text-anchor="end" fill="{c["text"]}">{escape(name)}</text>'
                            f'<text x="{LABEL_W}" y="{y + 28}" font-size="10.5" text-anchor="end" fill="{c["muted"]}">{escape(notes[name])}</text>')
            else:
                body.append(f'<text x="{LABEL_W}" y="{y + row_h / 2 + 4.5}" font-size="13" text-anchor="end" fill="{c["text"]}">{escape(name)}</text>')
            for i, (p, key, pair) in enumerate(((pb, "base", base), (ps, "skill", skill))):
                if p is None:
                    continue
                by = y + i * (BAR_H + GAP)
                w = PLOT_W * p / 100
                body.append(bar(x0, by, w, c[key]))
                body.append(f'<text x="{x0 + w + 6}" y="{by + BAR_H - 1.5}" font-size="11.5" fill="{c["muted"]}">'
                            f'{round(p)}%<tspan fill-opacity="0.75"> ({pair[0]}/{pair[1]})</tspan></text>')
            y += row_h + ROW_GAP
        y += 14
    height = y + 34
    grid = []
    for t in (0, 25, 50, 75, 100):
        gx = x0 + PLOT_W * t / 100
        grid.append(f'<line x1="{gx}" y1="84" x2="{gx}" y2="{height - 44}" stroke="{c["grid"]}" stroke-width="1"/>')
        grid.append(f'<text x="{gx}" y="{height - 26}" font-size="11" text-anchor="middle" fill="{c["muted"]}">{t}%</text>')
    lx = W - 320
    legend = (f'<rect x="{lx}" y="46" width="12" height="12" rx="3" fill="{c["base"]}"/>'
              f'<text x="{lx + 18}" y="56.5" font-size="13" fill="{c["text"]}">Without the skill</text>'
              f'<rect x="{lx + 160}" y="46" width="12" height="12" rx="3" fill="{c["skill"]}"/>'
              f'<text x="{lx + 178}" y="56.5" font-size="13" fill="{c["text"]}">With the skill</text>')
    head = (f'<text x="24" y="32" font-size="18" font-weight="700" fill="{c["text"]}">Same model, same tools: with vs without '
            f'ground-truth-travel</text>'
            f'<text x="24" y="56" font-size="12.5" fill="{c["muted"]}">9 trip-planning tasks, each run with and without the skill · share of checks passed</text>')
    note = (f'<text x="24" y="{height - 8}" font-size="11" fill="{c["muted"]}">The judge never saw which answer used the skill. Every check and prompt: evals/tasks.json. '
            f'Full table: evals/RESULTS.md</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" '
            f'font-family="{FONT}" role="img" aria-label="Bar chart: share of checks passed with and without the skill, '
            f'overall and by failure type">'
            f'<rect width="{W}" height="{height}" rx="12" fill="{c["surface"]}"/>{"".join(grid)}{head}{legend}'
            f'{"".join(body)}{note}</svg>')


if __name__ == "__main__":
    out = ROOT / "docs" / "images"
    for m in MODES:
        (out / f"results-{m}.svg").write_text(svg(m))
        print(out / f"results-{m}.svg")
