# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "matplotlib", "plotly"]
# ///
"""
Figure 01: saturation vs permeability of the soft magnetic materials.

Reads the filters from notes/hardware/Soft magnetic materials.base, collects the matching notes,
and writes three variants next to this script (PNG + interactive HTML each):
  01a  matrix colours + ordered materials as a red x
  01b  matrix colours, no x
  01c  one colour, no x

Run from anywhere:   uv run figures/01_soft_magnetic_bsat_vs_mu/make.py

Nothing here depends on the current data: axis padding and the nudge between overlapping
ranges scale with the data range, the top matrices are recomputed every run, and new
matrices / companies / folders are picked up automatically.
"""
from __future__ import annotations

import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_shared"))
import vaultplot as vp  # noqa: E402
from vaultplot import frontmatter, parse_upper, parse_value  # noqa: E402

# ---------- settings (the only things meant to be edited) ----------
VAULT = vp.VAULT
BASE_FILE = VAULT / "notes" / "hardware" / "Soft magnetic materials.base"
OUT_DIR = Path(__file__).resolve().parent

MU_KEY = "Permeability"
JS_KEY = "Magnetic saturation (T)"
MATRIX_KEY = "Matrix"
STATUS_KEY = "Status"
ORDERED_STATUS = "ordered"  # notes whose Status starts with this (any case) are drawn as an x
TOP_N = 3  # matrices that get their own colour; the rest are "Other matrices"

# Colour = polymer matrix, from the shared palette. If TOP_N is raised above 3 the extra slots
# are used, but they are less distinct.
PALETTE = vp.PALETTE
OTHER_COLOR = vp.GREY
MONO_COLOR = vp.GREY       # single colour for the uncoloured variant (no matrix encoding)
KEY_COLOR = vp.INK         # dark grey for the generic legend symbols (range, hollow) in every plot
ORDERED_COLOR = "#d62728"  # red x for ordered materials
ORDERED_SCALE = 2.2        # x size relative to a normal point

# Variants, lettered in the order they build on each other. File names carry the figure number so
# they stay unique across folders (Obsidian embeds and LaTeX both find them by name).
NAME_FULL = "01a_bsat_vs_mu_ordered"
NAME_NO_ORDERED = "01b_bsat_vs_mu_coloured"
NAME_UNCOLOURED = "01c_bsat_vs_mu_uncoloured"

POINT_D = 5.0        # point diameter, pt (PNG)
LINE_W = POINT_D     # range line width = point diameter, so a range reads as one shape
POINT_PX = 7         # point diameter, px (HTML)
LINE_PX = POINT_PX   # same rule for the HTML
DODGE_FRAC = 0.006   # nudge between ranges at the same saturation, as a fraction of the x-span
SAME_X_FRAC = 0.004  # ranges closer than this fraction of the x-span count as "same saturation"
PAD_FRAC = 0.03      # axis padding, as a fraction of the data span



def normalise_matrix(v) -> str:
    """One label per polymer, however it's written: 'PA 12'/'PA12*' -> PA12, 'PA6.6' -> PA66,
    'PPA (PA9T)' -> PPA, lists like 'PP, PBT, PA12' -> Multiple, empty/n/a -> Unknown."""
    if v is None:
        return "Unknown"
    if isinstance(v, list):
        return "Multiple" if len(v) > 1 else normalise_matrix(v[0] if v else None)
    s = str(v).strip()
    if not s or s.lower() in {"n/a", "na", "-", "unknown"}:
        return "Unknown"
    s = re.sub(r"\(.*?\)", "", s).replace("*", "")
    if re.search(r"[,;+&]|\band\b|/", s):
        return "Multiple"
    s = re.sub(r"\s+", "", s).upper()
    s = re.sub(r"^PA(\d)\.(\d)$", r"PA\1\2", s)  # PA6.6 -> PA66
    return s or "Unknown"


def collect():
    keep, desc = vp.load_base_filter(BASE_FILE)
    rows, skipped = [], []
    for path, rel in vp.vault_notes():
        fm = frontmatter(path)
        if not fm or not keep(fm, rel):
            continue
        mu_raw, js_raw = fm.get(MU_KEY), fm.get(JS_KEY)
        mu, js = parse_value(mu_raw), parse_value(js_raw)
        if mu is None and js is None:
            skipped.append(path.stem)
            continue
        rows.append({
            "note": path.stem,
            "manufacturer": str(fm.get("Manufacturer") or "n/a").replace("[[", "").replace("]]", ""),
            "matrix_raw": str(fm.get(MATRIX_KEY) or "n/a"),
            "filler": str(fm.get("Filler") or "n/a"),
            "matrix": normalise_matrix(fm.get(MATRIX_KEY)),
            "mu_raw": "n/a" if mu_raw in (None, "") else str(mu_raw),
            "js_raw": "n/a" if js_raw in (None, "") else str(js_raw),
            "mu": mu if mu is not None else 0.0,
            "js": js if js is not None else 0.0,
            "mu_hi": parse_upper(mu_raw) if mu is not None else None,
            "js_hi": parse_upper(js_raw) if js is not None else None,
            "filled": mu is None or js is None,
            "ordered": str(fm.get(STATUS_KEY) or "").strip().lower().startswith(ORDERED_STATUS),
        })
    return rows, skipped, desc


def mu_max(r):
    return r["mu_hi"] if r["mu_hi"] is not None else r["mu"]


def pick_top(rows):
    """Matrices that appear most often in the top third by permeability (upper end of ranges);
    ties go to the higher best value. 'Unknown' never counts as a material."""
    ranked = sorted(rows, key=mu_max, reverse=True)
    top_third = ranked[: max(1, math.ceil(len(ranked) / 3))]
    best = {}
    for r in ranked:
        best.setdefault(r["matrix"], mu_max(r))
    counts = Counter(r["matrix"] for r in top_third if r["matrix"] != "Unknown")
    order = sorted(counts, key=lambda m: (-counts[m], -best[m]))
    rest = sorted((m for m in best if m not in order and m != "Unknown"), key=lambda m: -best[m])
    return (order + rest)[:TOP_N], counts, len(top_third)


# ---------- geometry (all relative to the data, nothing absolute) ----------
def data_span(values):
    lo, hi = min(values), max(values)
    return lo, hi, (hi - lo) or abs(hi) or 1.0


def assign_dodge(rows):
    """Spread vertical range lines that sit at (nearly) the same saturation so they don't hide each other."""
    xs = [r["js"] for r in rows] + [r["js_hi"] for r in rows if r["js_hi"] is not None]
    _, _, span = data_span(xs)
    tol, step = SAME_X_FRAC * span, DODGE_FRAC * span
    vertical = sorted((r for r in rows if r["mu_hi"] is not None and r["js_hi"] is None), key=lambda r: r["js"])
    for r in rows:
        r["dx"] = 0.0
    clusters, current = [], []
    for r in vertical:
        if current and r["js"] - current[-1]["js"] > tol:
            clusters.append(current)
            current = []
        current.append(r)
    if current:
        clusters.append(current)
    for group in clusters:
        if len(group) > 1:
            group.sort(key=lambda r: (r["mu"], mu_max(r)))
            for k, r in enumerate(group):
                r["dx"] = (k - (len(group) - 1) / 2) * step


def ends(r):
    """Points to draw: one point, or both ends of a measured range."""
    x_lo, x_hi = r["js"] + r["dx"], (r["js_hi"] if r["js_hi"] is not None else r["js"]) + r["dx"]
    y_lo, y_hi = r["mu"], mu_max(r)
    return [(x_lo, y_lo)] if (x_lo, y_lo) == (x_hi, y_hi) else [(x_lo, y_lo), (x_hi, y_hi)]


def axis_limits(rows):
    pts = [p for r in rows for p in ends(r)]
    x0, x1, xs = data_span([p[0] for p in pts] + [0.0])
    y0, y1, ys = data_span([p[1] for p in pts] + [0.0])
    return (x0 - PAD_FRAC * xs, x1 + PAD_FRAC * xs), (y0 - PAD_FRAC * ys, y1 + PAD_FRAC * ys)


def emptiest_corner(rows):
    """Plot corner whose region holds the fewest points, so an in-plot legend covers as little data as possible."""
    (xl, xr), (yb, yt) = axis_limits(rows)
    pts = [p for r in rows for p in ends(r)]
    def count(right, top):
        x_cut = xl + (0.6 if right else 0.4) * (xr - xl)
        y_cut = yb + (0.55 if top else 0.45) * (yt - yb)
        return sum((x >= x_cut if right else x <= x_cut) and (y >= y_cut if top else y <= y_cut) for x, y in pts)
    return min([(True, True), (False, True), (True, False), (False, False)], key=lambda c: count(*c))


def encodings(rows, top, mono=False):
    """Colour per top matrix; everything else is grey 'Other matrices'. mono: one colour for everything."""
    if mono:
        return ["All"], {"All": MONO_COLOR}, (lambda r: "All")

    def group(r):
        return r["matrix"] if r["matrix"] in top else "Other matrices"
    order = list(top) + (["Other matrices"] if any(r["matrix"] not in top for r in rows) else [])
    colour = {m: PALETTE[i % len(PALETTE)] for i, m in enumerate(top)}
    colour["Other matrices"] = OTHER_COLOR
    return order, colour, group


# ---------- output ----------
NOTE_TEXT = "'< x' plotted at x. Ranges at the same saturation are nudged apart slightly."


def plot_png(rows, top, name, mono=False):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    order, colour, group = encodings(rows, top, mono)
    key = KEY_COLOR
    fig, ax = plt.subplots(figsize=(9, 6), dpi=200)
    layer = {g: i for i, g in enumerate(reversed(order))}  # "Other matrices" lowest, top matrix highest

    # Pass 1: every range line. Pass 2: every point. Points always sit on top of lines,
    # whatever the data, because all lines get a lower z-order than any point.
    for r in rows:
        pts = ends(r)
        if len(pts) == 2:
            g = group(r)
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=colour[g], linewidth=LINE_W,
                    alpha=0.5 if r["filled"] else 1.0, solid_capstyle="round", zorder=1 + layer[g] * 0.01)
    for r in rows:
        g, c = group(r), colour[group(r)]
        pts = ends(r)
        if r["ordered"]:  # ordered materials: a larger red x, always on top
            ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=(POINT_D * ORDERED_SCALE) ** 2, marker="X",
                       facecolors=ORDERED_COLOR, edgecolors="white", linewidths=0.6, zorder=30 + layer[g])
            continue
        ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=POINT_D ** 2, marker="o",
                   facecolors="none" if r["filled"] else c, edgecolors=c, linewidths=1.2 if r["filled"] else 0,
                   zorder=10 + layer[g])

    ax.set_xlabel("Magnetic saturation (T)")
    ax.set_ylabel("Relative permeability $\\mu_r$")
    ax.set_title("Soft magnetic materials: saturation vs permeability")
    ax.grid(True, alpha=0.3)
    ax.set_axisbelow(True)
    (xl, xr), (yb, yt) = axis_limits(rows)
    ax.set_xlim(xl, xr)
    ax.set_ylim(yb, yt)

    handles = [] if mono else [
        Line2D([], [], marker="o", linestyle="", markersize=POINT_D + 2, markerfacecolor=colour[g],
               markeredgewidth=0, label=f"{g} ({sum(group(r) == g for r in rows)})") for g in order]
    if any(len(ends(r)) == 2 for r in rows):
        handles.append(Line2D([0, 1], [0, 0], linestyle="-", linewidth=LINE_W, solid_capstyle="round",
                              color=key, label="Range: lower to upper value"))
    if any(r["ordered"] for r in rows):
        handles.append(Line2D([], [], marker="X", linestyle="", markersize=POINT_D * ORDERED_SCALE + 1,
                              markerfacecolor=ORDERED_COLOR,
                              markeredgecolor="white", label="x = ordered (Status)"))
    if any(r["filled"] for r in rows):
        handles.append(Line2D([], [], marker="o", linestyle="", markersize=POINT_D + 2, markerfacecolor="none",
                              markeredgecolor=key, label="Hollow = one value missing, plotted at 0"))
    # Inside the axes; matplotlib picks the position that covers the fewest data points.
    if handles:
        ax.legend(handles=handles, title=None if mono else "Polymer matrix", loc="best", fontsize=8, title_fontsize=9,
                  frameon=True, framealpha=0.85, edgecolor="#dddddd")
    footer = NOTE_TEXT if mono else f"Top {len(top)} matrices by permeability coloured. {NOTE_TEXT}"
    fig.text(0.01, 0.01, footer, fontsize=8, color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    outs = vp.save_matplotlib(fig, OUT_DIR, name)
    plt.close(fig)
    return outs


def plot_html(rows, top, name, mono=False):
    import plotly.graph_objects as go

    order, colour, group = encodings(rows, top, mono)
    hover = ("<b>%{customdata[0]}</b><br>Manufacturer: %{customdata[1]}<br>Matrix: %{customdata[2]}"
             "<br>Filler: %{customdata[3]}<br>Permeability: %{customdata[4]}"
             "<br>Saturation (T): %{customdata[5]}%{customdata[6]}<extra></extra>")
    line_traces, point_traces = [], []
    ox, oy, odata = [], [], []  # ordered materials go into one red-x trace drawn last
    for g in reversed(order):  # later traces draw on top: "Other matrices" first, top matrix last
        c, members = colour[g], [r for r in rows if group(r) == g]
        xs, ys, data, open_flags, lx, ly = [], [], [], [], [], []
        for r in members:
            pts = ends(r)
            missing = " (one value missing, plotted at 0)" if r["filled"] else ""
            for k, (x, y) in enumerate(pts):
                end = "" if len(pts) == 1 else (" (range, lower end)" if k == 0 else " (range, upper end)")
                d = [r["note"], r["manufacturer"], r["matrix_raw"], r["filler"], r["mu_raw"], r["js_raw"], missing + end]
                if r["ordered"]:
                    ox.append(x); oy.append(y); odata.append(d)
                else:
                    xs.append(x); ys.append(y); open_flags.append(r["filled"]); data.append(d)
            if len(pts) == 2:
                lx += [pts[0][0], pts[1][0], None]
                ly += [pts[0][1], pts[1][1], None]
        if lx:
            line_traces.append(go.Scatter(x=lx, y=ly, mode="lines", line=dict(color=c, width=LINE_PX),
                                          opacity=1.0, hoverinfo="skip", legendgroup=g, showlegend=False))
        point_traces.append(go.Scatter(
            x=xs, y=ys, mode="markers", legendgroup=g, legendrank=order.index(g),
            name="Point" if mono else f"{g} ({len(members)})",
            showlegend=not mono,
            marker=dict(size=POINT_PX, color=c,
                        symbol=["circle-open" if f else "circle" for f in open_flags],
                        line=dict(width=[1.5 if f else 0 for f in open_flags], color=c)),
            customdata=data, hovertemplate=hover,
        ))
    # Generic legend entries in dark grey (no data), so every plot explains the symbols the same way.
    key_traces = []
    if line_traces:
        key_traces.append(go.Scatter(x=[None], y=[None], mode="lines", line=dict(color=KEY_COLOR, width=LINE_PX),
                                     name="Range: lower to upper value", hoverinfo="skip"))
    if ox:
        key_traces.append(go.Scatter(x=ox, y=oy, mode="markers", name="x = ordered (Status)",
                                     marker=dict(size=POINT_PX * ORDERED_SCALE, color=ORDERED_COLOR, symbol="x",
                                                 line=dict(width=0.8, color="white")),
                                     customdata=odata, hovertemplate=hover))
    if any(r["filled"] for r in rows):
        key_traces.append(go.Scatter(x=[None], y=[None], mode="markers", name="Hollow = one value missing, plotted at 0",
                                     marker=dict(size=POINT_PX, color=KEY_COLOR, symbol="circle-open",
                                                 line=dict(width=1.5, color=KEY_COLOR)), hoverinfo="skip"))
    # All lines first, then all points, so points are always drawn on top of lines.
    for i, t in enumerate(key_traces):
        t.legendrank = 100 + i  # symbol explanations after the matrix entries
    fig = go.Figure(data=line_traces + point_traces + key_traces)
    (xl, xr), (yb, yt) = axis_limits(rows)
    right, upper = emptiest_corner(rows)  # Plotly has no "best" legend position, so pick the emptiest corner
    fig.update_layout(
        title="Soft magnetic materials: saturation vs permeability",
        xaxis=dict(title="Magnetic saturation (T)", range=[xl, xr]),
        yaxis=dict(title="Relative permeability µr", range=[yb, yt]),
        template="plotly_white",
        legend=dict(title=None if mono else "Matrix", traceorder="normal", x=0.99 if right else 0.01, y=0.99 if upper else 0.01,
                    xanchor="right" if right else "left", yanchor="top" if upper else "bottom",
                    bgcolor="rgba(255,255,255,0.85)", bordercolor="#dddddd", borderwidth=1),
        annotations=[dict(text=f"Joined points = range (lower and upper value). Open marker = one value missing, plotted at 0"
                               f"{', x = ordered' if any(r['ordered'] for r in rows) else ''}. {NOTE_TEXT}",
                          xref="paper", yref="paper", x=0, y=-0.13, showarrow=False, font=dict(size=11, color="#666"))],
        margin=dict(b=90),
    )
    return vp.save_plotly_html(fig, OUT_DIR, name)


def main():
    rows, skipped, desc = collect()
    print(f"Base: {vp.rel(BASE_FILE)}  (view: {desc['view']})")
    print(f"  view filters: {desc['view filters']}")
    if desc["base filters"]:
        print(f"  base filters: {desc['base filters']}")
    vp.print_warnings()
    if not rows:
        sys.exit("No plottable notes found.")
    top, counts, n_top = pick_top(rows)
    assign_dodge(rows)
    plain = [dict(r, ordered=False) for r in rows]  # same data, ordered materials drawn as normal points
    outputs = []
    for data, name, mono in ((rows, NAME_FULL, False), (plain, NAME_NO_ORDERED, False), (plain, NAME_UNCOLOURED, True)):
        outputs += plot_png(data, top, name, mono) + [plot_html(data, top, name, mono)]
    print(f"Plotted: {len(rows)}  ({sum(r['filled'] for r in rows)} with one value missing -> 0, "
          f"{sum(len(ends(r)) == 2 for r in rows)} ranges)")
    print(f"Skipped (both values missing): {len(skipped)}  {', '.join(sorted(skipped))}")
    print(f"Matrices found: {', '.join(sorted({r['matrix'] for r in rows}))}")
    print(f"Top {len(top)} matrices (frequency in the top {n_top} by permeability): "
          + ", ".join(f"{m} ({counts.get(m, 0)})" for m in top))
    print("Wrote: " + "\n       ".join(vp.rel(p) for p in outputs))


if __name__ == "__main__":
    main()
