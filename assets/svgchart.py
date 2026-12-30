"""Tiny animated-SVG chart helpers (stdlib only). GitHub renders CSS animations inside SVG images.

Lines draw themselves in, bars grow, labels fade in. Dark card background so the charts read the
same in GitHub's light and dark themes.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

BG = "#0d1117"
PANEL = "#161b22"
GRID = "#30363d"
TEXT = "#e6edf3"
MUTED = "#8b949e"
PURPLE = "#9333ea"
PALETTE = ["#a855f7", "#22d3ee", "#f472b6", "#facc15", "#34d399", "#fb923c", "#60a5fa"]
FONT = "font-family='JetBrains Mono, SFMono-Regular, Menlo, Consolas, monospace'"

STYLE = """
<style>
  .draw { stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 2.6s ease-out forwards; }
  .grow { transform-box: fill-box; transform-origin: left center; transform: scaleX(0);
          animation: grow 1.1s cubic-bezier(.2,.8,.2,1) forwards; }
  .growy { transform-box: fill-box; transform-origin: center bottom; transform: scaleY(0);
           animation: growy 1.1s cubic-bezier(.2,.8,.2,1) forwards; }
  .fade { opacity: 0; animation: fade .6s ease-out forwards; }
  .pulse { animation: pulse 2.4s ease-in-out infinite; }
  @keyframes draw { to { stroke-dashoffset: 0; } }
  @keyframes grow { to { transform: scaleX(1); } }
  @keyframes growy { to { transform: scaleY(1); } }
  @keyframes fade { to { opacity: 1; } }
  @keyframes pulse { 0%,100% { opacity: .35; } 50% { opacity: 1; } }
</style>"""


def svg(width: int, height: int, body: list[str], title: str = "") -> str:
    head = (f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
            f"viewBox='0 0 {width} {height}' {FONT}>")
    t = f"<title>{escape(title)}</title>" if title else ""
    card = f"<rect width='{width}' height='{height}' rx='14' fill='{BG}'/>"
    return "\n".join([head, t, STYLE, card, *body, "</svg>"])


def text(x, y, s, size=12, fill=TEXT, anchor="start", weight="normal", cls="", delay=0.0):
    style = f" style='animation-delay:{delay:.2f}s'" if delay else ""
    c = f" class='{cls}'" if cls else ""
    return (f"<text x='{x:.1f}' y='{y:.1f}' font-size='{size}' fill='{fill}' text-anchor='{anchor}' "
            f"font-weight='{weight}'{c}{style}>{escape(str(s))}</text>")


def nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    import math
    span = hi - lo or 1
    step = 10 ** math.floor(math.log10(span / n))
    for m in (1, 2, 2.5, 5, 10):
        if span / (step * m) <= n:
            step *= m
            break
    start = math.ceil(lo / step) * step
    out, v = [], start
    while v <= hi + 1e-9:
        out.append(round(v, 10))
        v += step
    return out


def line_panel(x0, y0, w, h, series, title, xlabel="step", ylabel="loss", delay=0.0):
    """series: list of (label, xs, ys, color). Returns svg elements."""
    out = [f"<rect x='{x0}' y='{y0}' width='{w}' height='{h}' rx='10' fill='{PANEL}'/>",
           text(x0 + 16, y0 + 26, title, 14, TEXT, weight="bold")]
    px0, py0, pw, ph = x0 + 52, y0 + 44, w - 72, h - 84
    xs_all = [x for _, xs, _, _ in series for x in xs]
    ys_all = [y for _, _, ys, _ in series for y in ys]
    xmin, xmax = min(xs_all), max(xs_all)
    ymin, ymax = min(ys_all), max(ys_all)
    pad = (ymax - ymin) * 0.06
    ymin, ymax = ymin - pad, ymax + pad
    X = lambda v: px0 + (v - xmin) / ((xmax - xmin) or 1) * pw
    Y = lambda v: py0 + ph - (v - ymin) / ((ymax - ymin) or 1) * ph
    for t in nice_ticks(ymin, ymax, 5):
        out.append(f"<line x1='{px0}' x2='{px0 + pw}' y1='{Y(t):.1f}' y2='{Y(t):.1f}' stroke='{GRID}' stroke-width='1'/>")
        out.append(text(px0 - 8, Y(t) + 4, f"{t:g}", 10, MUTED, "end"))
    for t in nice_ticks(xmin, xmax, 5):
        out.append(text(X(t), py0 + ph + 16, f"{t:g}", 10, MUTED, "middle"))
    out.append(text(px0 + pw / 2, y0 + h - 10, xlabel, 10, MUTED, "middle"))
    for i, (label, xs, ys, color) in enumerate(series):
        d = " ".join(f"{'M' if j == 0 else 'L'}{X(a):.1f},{Y(b):.1f}" for j, (a, b) in enumerate(zip(xs, ys)))
        out.append(f"<path d='{d}' pathLength='1' fill='none' stroke='{color}' stroke-width='2.4' "
                   f"stroke-linejoin='round' stroke-linecap='round' class='draw' "
                   f"style='animation-delay:{delay + i * 0.35:.2f}s'/>")
        lx = px0 + pw - 150 + i * 75
        out.append(f"<rect x='{lx}' y='{y0 + 16}' width='14' height='4' rx='2' fill='{color}'/>")
        out.append(text(lx + 20, y0 + 22, label, 11, TEXT))
        # end point marker + value
        ex, ey = X(xs[-1]), Y(ys[-1])
        out.append(f"<circle cx='{ex:.1f}' cy='{ey:.1f}' r='4' fill='{color}' class='fade' "
                   f"style='animation-delay:{delay + 2.4 + i * 0.35:.2f}s'/>")
        out.append(text(ex - 8, ey - 10 - i * 14, f"{ys[-1]:.2f}", 11, color, "end", "bold", "fade",
                        delay + 2.5 + i * 0.35))
    return out


def stacked_hbars(x0, y0, w, rows, stages, colors, goal=None, unit="ms", title="", row_h=34, label_w=260,
                  delay=0.0):
    """rows: list of (label, {stage: value}, total_label). Bars grow stage by stage."""
    out = []
    if title:
        out.append(text(x0, y0, title, 15, TEXT, weight="bold"))
        y0 += 18
    # legend
    lx = x0
    for s, c in zip(stages, colors):
        out.append(f"<rect x='{lx}' y='{y0}' width='12' height='12' rx='3' fill='{c}'/>")
        out.append(text(lx + 17, y0 + 10, s, 11, MUTED))
        lx += 17 + 8 * len(s) + 22
    y0 += 30
    vmax = max(sum(v.values()) for _, v, _ in rows)
    if goal:
        vmax = max(vmax, goal * 1.05)
    bx0, bw = x0 + label_w, w - label_w - 90
    S = lambda v: v / vmax * bw
    for i, (label, vals, total) in enumerate(rows):
        y = y0 + i * row_h
        out.append(text(bx0 - 12, y + row_h / 2 + 2, label, 11, TEXT, "end"))
        left = bx0
        d0 = delay + i * 0.25
        for j, (s, c) in enumerate(zip(stages, colors)):
            v = vals.get(s, 0)
            if v <= 0:
                continue
            out.append(f"<rect x='{left:.1f}' y='{y + 6}' width='{max(S(v), 1):.1f}' height='{row_h - 12}' rx='3' "
                       f"fill='{c}' class='grow' style='animation-delay:{d0 + j * 0.18:.2f}s'/>")
            if S(v) > 34:
                out.append(text(left + S(v) / 2, y + row_h / 2 + 4, f"{v:.0f}", 10, BG, "middle", "bold", "fade",
                                d0 + j * 0.18 + 0.6))
            left += S(v)
        out.append(text(left + 8, y + row_h / 2 + 4, total, 12, TEXT, weight="bold", cls="fade",
                        delay=d0 + len(stages) * 0.18 + 0.5))
    if goal:
        gx = bx0 + S(goal)
        out.append(f"<line x1='{gx:.1f}' x2='{gx:.1f}' y1='{y0 - 6}' y2='{y0 + len(rows) * row_h}' stroke='#ef4444' "
                   f"stroke-width='2' stroke-dasharray='5 4' class='pulse'/>")
        out.append(text(gx + 4, y0 + len(rows) * row_h + 14, f"{goal:g} {unit} goal", 11, "#ef4444"))
    return out, y0 + len(rows) * row_h + 24


def grouped_vbars(x0, y0, w, h, groups, series_names, colors, title="", ymax=None, suffix="%", delay=0.0):
    """groups: list of (group label, [value per series])."""
    out = [f"<rect x='{x0}' y='{y0}' width='{w}' height='{h}' rx='10' fill='{PANEL}'/>"]
    if title:
        out.append(text(x0 + 16, y0 + 26, title, 14, TEXT, weight="bold"))
    lx = x0 + w - 16
    for name, c in reversed(list(zip(series_names, colors))):
        if not name:
            continue
        lx -= 8 * len(name) + 30
        out.append(f"<rect x='{lx}' y='{y0 + 16}' width='12' height='12' rx='3' fill='{c}'/>")
        out.append(text(lx + 17, y0 + 26, name, 11, TEXT))
    px0, py0, pw, ph = x0 + 46, y0 + 50, w - 66, h - 90
    vmax = ymax or max(v for _, vs in groups for v in vs) * 1.15 or 1
    Y = lambda v: py0 + ph - v / vmax * ph
    for t in nice_ticks(0, vmax, 5):
        out.append(f"<line x1='{px0}' x2='{px0 + pw}' y1='{Y(t):.1f}' y2='{Y(t):.1f}' stroke='{GRID}'/>")
        out.append(text(px0 - 8, Y(t) + 4, f"{t:g}", 10, MUTED, "end"))
    gw = pw / len(groups)
    bw = gw * 0.7 / len(series_names)
    for i, (glabel, vals) in enumerate(groups):
        gx = px0 + i * gw + gw * 0.15
        for j, v in enumerate(vals):
            bx = gx + j * bw
            hgt = max(ph - (Y(v) - py0), 1.5)
            d = delay + i * 0.3 + j * 0.15
            fill = colors[i] if len(series_names) == 1 and len(colors) == len(groups) else colors[j]
            out.append(f"<rect x='{bx:.1f}' y='{Y(v):.1f}' width='{bw - 6:.1f}' height='{hgt:.1f}' rx='4' "
                       f"fill='{fill}' class='growy' style='animation-delay:{d:.2f}s'/>")
            out.append(text(bx + (bw - 6) / 2, Y(v) - 7, f"{v:g}{suffix}", 11, TEXT, "middle", "bold", "fade", d + 0.8))
        out.append(text(px0 + i * gw + gw / 2, py0 + ph + 20, glabel, 11, MUTED, "middle"))
    return out


def stat_cards(x0, y0, w, cards, delay=0.0):
    """cards: list of (big value, label). Evenly spaced, fading in one by one."""
    out = []
    cw = (w - (len(cards) - 1) * 14) / len(cards)
    for i, (big, label) in enumerate(cards):
        cx = x0 + i * (cw + 14)
        d = delay + i * 0.2
        out.append(f"<g class='fade' style='animation-delay:{d:.2f}s'>"
                   f"<rect x='{cx:.1f}' y='{y0}' width='{cw:.1f}' height='78' rx='10' fill='{PANEL}' "
                   f"stroke='{PURPLE}' stroke-opacity='.55'/>"
                   + text(cx + cw / 2, y0 + 38, big, 22, "#c084fc", "middle", "bold")
                   + text(cx + cw / 2, y0 + 60, label, 11, MUTED, "middle") + "</g>")
    return out
