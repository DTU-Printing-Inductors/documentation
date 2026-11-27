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
  01d  permeability per compound (bars, matrix colours) over the permeability score bands of the
       criteria note
  01e  soft magnetic grades per matrix (bars) over the availability score bands of the criteria note
  01f  table of the PA12 compounds, 01g of the PA6 compounds (TABLES), sorted by permeability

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
NAME_MU_BARS = "01d_permeability_bars"
NAME_GRADE_BARS = "01e_grades_per_matrix_bars"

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


def plot_png(rows, top, name, mono=False, title=None, footer=None):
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
    ax.set_title(title or "Soft magnetic materials: saturation vs permeability")
    ax.grid(True, alpha=0.3)
    ax.set_axisbelow(True)
    (xl, xr), (yb, yt) = axis_limits(rows)
    ax.set_xlim(xl, xr)
    ax.set_ylim(yb, yt)

    handles = [] if mono else [
        Line2D([], [], marker="o", linestyle="", markersize=POINT_D + 2, markerfacecolor=colour[g],
               markeredgewidth=0, label=f"{g} ({sum(group(r) == g for r in rows)})") for g in order
        if any(group(r) == g for r in rows)]  # no entry for a matrix with no points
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
    footer = footer or (NOTE_TEXT if mono else f"Top {len(top)} matrices by permeability coloured. {NOTE_TEXT}")
    fig.text(0.01, 0.01, footer, fontsize=8, color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    outs = vp.save_matplotlib(fig, OUT_DIR, name)
    plt.close(fig)
    return outs


def plot_html(rows, top, name, mono=False, title=None):
    import plotly.graph_objects as go

    order, colour, group = encodings(rows, top, mono)
    hover = ("<b>%{customdata[0]}</b><br>Manufacturer: %{customdata[1]}<br>Matrix: %{customdata[2]}"
             "<br>Filler: %{customdata[3]}<br>Permeability: %{customdata[4]}"
             "<br>Saturation (T): %{customdata[5]}%{customdata[6]}<extra></extra>")
    line_traces, point_traces = [], []
    ox, oy, odata = [], [], []  # ordered materials go into one red-x trace drawn last
    for g in reversed(order):  # later traces draw on top: "Other matrices" first, top matrix last
        c, members = colour[g], [r for r in rows if group(r) == g]
        if not members:  # no legend entry for a matrix with no points
            continue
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
        title=title or "Soft magnetic materials: saturation vs permeability",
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


# ---------- 01d: permeability per compound, with the score bands of the criteria note ----------
CRITERIA_NOTE = VAULT / "notes" / "hardware" / "materials" / "unfilled material categories" / \
    "Unfilled materials printability evaluation criteria.md"
BAND_CRITERION = "Permeability"
# Same green (5) -> grey (3) -> red (1) as figure 04c.
BAND_COLOURS = {5: "#1e8e3e", 4: "#9fd3a5", 3: "#d9d8d2", 2: "#f2a7a1", 1: "#d03b3b"}
BAND_ALPHA = 0.34  # how strongly the score bands are shaded


def permeability_bands():
    """[(score, lo, hi)] from the bullets under '### Permeability' in the criteria note (higher is better)."""
    text = CRITERIA_NOTE.read_text(encoding="utf-8")
    m = re.search(rf"^###\s+{BAND_CRITERION}\s*$(.*?)(?=^#{{1,3}}\s|\Z)", text, re.M | re.S)
    if not m:
        vp.warnings.append(f"criteria note has no '### {BAND_CRITERION}' section; 01d drawn without bands")
        return []
    bands = []
    for score, txt in re.findall(r"^-\s*\*\*(\d)\s*:\*\*\s*(.+)$", m.group(1), re.M):
        if r := re.search(rf"({vp.NUM})\s*[–-]\s*({vp.NUM})", txt):
            bands.append((int(score), float(r[1]), float(r[2])))
        elif r := re.search(rf"(≥|>=|>)\s*({vp.NUM})", txt):
            bands.append((int(score), float(r[2]), math.inf))
        elif r := re.search(rf"(≤|<=|<)\s*({vp.NUM})", txt):
            bands.append((int(score), 0.0, float(r[2])))
    return sorted(bands, key=lambda b: b[1])


def plot_mu_bars(rows, top, name):
    """Horizontal bar per compound (upper end of its permeability), one colour, no names: it shows the
    spread of permeabilities against the criteria note's score bands, with the number of compounds in
    each band. A range shows its lower part solid and the rest lighter."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    import plotly.graph_objects as go

    data = sorted([r for r in rows if r["mu_raw"] != "n/a"], key=lambda r: (mu_max(r), r["mu"]))
    bands = permeability_bands()
    bar_c = vp.INK
    xmax = max(mu_max(r) for r in data) * 1.12
    n = len(data)

    def in_band(v, lo, hi):  # a value on a limit gets the better score, as in the base
        return lo <= v < hi

    fig, ax = plt.subplots(figsize=(10, 0.2 * n + 2.1), dpi=200)
    for score, lo, hi in bands:
        ax.axvspan(lo, min(hi, xmax), color=BAND_COLOURS.get(score, "#eeeeee"), alpha=BAND_ALPHA, lw=0, zorder=0)
        k = sum(in_band(mu_max(r), lo, hi) for r in data)
        ax.text((lo + min(hi, xmax)) / 2, n - 0.1, f"score {score}", ha="center", va="bottom", fontsize=9,
                color="#444444", fontweight="bold")
        ax.text((lo + min(hi, xmax)) / 2, n + 0.95, f"{k} compound{'' if k == 1 else 's'}", ha="center",
                va="bottom", fontsize=8, color="#666666")
        if lo > 0:
            ax.axvline(lo, color="#ffffff", lw=1.2, zorder=0.5)
    for i, r in enumerate(data):
        c = bar_c
        hi = mu_max(r)
        if r["mu_hi"] is not None:  # range: solid to the lower end, lighter to the upper end
            ax.barh(i, r["mu"], color=c, height=0.66, zorder=2)
            ax.barh(i, hi - r["mu"], left=r["mu"], color=c, alpha=0.45, height=0.66, zorder=2)
        else:
            ax.barh(i, hi, color=c, height=0.66, zorder=2)
        ax.text(hi + xmax * 0.008, i, r["mu_raw"], va="center", fontsize=7.5, color="#444444", zorder=3)
    ax.set_yticks([])
    ax.set_xlim(0, xmax); ax.set_ylim(-0.6, n + 1.9)
    ax.set_xlabel("Relative permeability $\\mu_r$ (upper end of a range)")
    ax.set_title(f"Permeability of the {n} soft magnetic compounds against the score bands", pad=10)
    ax.tick_params(axis="y", length=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    fig.text(0.01, 0.005, f"One bar per compound, sorted. Lighter part: a range, up to its upper value (the value scored). "
             f"Bands from the '{BAND_CRITERION}' criterion in the criteria note.", fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    outs = vp.save_matplotlib(fig, OUT_DIR, name)
    plt.close(fig)

    gfig = go.Figure()
    for members in (data,):
        gfig.add_bar(y=[r["note"] for r in members], x=[mu_max(r) for r in members], orientation="h",
                     name="Compound", marker_color=bar_c, showlegend=False,
                     customdata=[[r["mu_raw"], r["matrix_raw"], r["manufacturer"]] for r in members],
                     hovertemplate="<b>%{y}</b><br>Permeability: %{customdata[0]}<br>Matrix: %{customdata[1]}"
                                   "<br>Manufacturer: %{customdata[2]}<extra></extra>")
    for score, lo, hi in bands:
        gfig.add_vrect(x0=lo, x1=min(hi, xmax), fillcolor=BAND_COLOURS.get(score, "#eeeeee"), opacity=BAND_ALPHA,
                       line_width=0, layer="below", annotation_text=f"score {score}", annotation_position="top")
    gfig.update_layout(title="Soft magnetic compounds: permeability and score bands", template="plotly_white",
                       barmode="overlay", height=22 * n + 200,
                       yaxis=dict(categoryorder="array", categoryarray=[r["note"] for r in data], showticklabels=False),
                       xaxis=dict(title="Relative permeability µr (upper end of a range)", range=[0, xmax]))
    outs.append(vp.save_plotly_html(gfig, OUT_DIR, name))
    return outs


# ---------- 01e: soft magnetic grades per matrix, with the availability score bands ----------
POLYMER_NOTES = CRITERIA_NOTE.parent / "notes"   # one note per matrix (reference materials excluded)
GRADES_CRITERION = "Soft magnetic availability"
GRADES_KEY = "Soft magnetic grades"


def criterion_bands(criterion):
    """[(score, lo, hi)] from the bullets under '### <criterion>' in the criteria note, higher is better.
    Understands 'a–b', '≥ a', '≤ b', 'N or more' and a plain count 'N' (which covers N up to N+1)."""
    text = CRITERIA_NOTE.read_text(encoding="utf-8")
    m = re.search(rf"^###\s+{re.escape(criterion)}\s*$(.*?)(?=^#{{1,3}}\s|\Z)", text, re.M | re.S)
    if not m:
        vp.warnings.append(f"criteria note has no '### {criterion}' section; drawn without bands")
        return []
    bands = []
    for score, txt in re.findall(r"^-\s*\*\*(\d)\s*:\*\*\s*(.+)$", m.group(1), re.M):
        if r := re.search(rf"({vp.NUM})\s*[–-]\s*({vp.NUM})", txt):
            bands.append((int(score), float(r[1]), float(r[2])))
        elif r := re.search(rf"(≥|>=|>)\s*({vp.NUM})", txt):
            bands.append((int(score), float(r[2]), math.inf))
        elif r := re.search(rf"(≤|<=|<)\s*({vp.NUM})", txt):
            bands.append((int(score), 0.0, float(r[2])))
        elif r := re.search(rf"({vp.NUM})\s+or\s+more", txt):
            bands.append((int(score), float(r[1]), math.inf))
        elif r := re.search(rf"^\s*({vp.NUM})\b", txt):
            bands.append((int(score), float(r[1]), float(r[1]) + 1))
    return sorted(bands, key=lambda b: b[1])


def plot_grade_bars(name):
    """Horizontal bar per matrix: how many soft magnetic compounds (grades) use it, over the score
    bands of the availability criterion. Counts are whole numbers, so band edges sit halfway between."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import plotly.graph_objects as go

    data = []
    for path in sorted(POLYMER_NOTES.glob("*.md")):  # top folder only: reference materials have no grades
        n = parse_value((frontmatter(path) or {}).get(GRADES_KEY))
        if n:
            data.append((path.stem, int(n)))
    if not data:
        vp.warnings.append(f"no polymer note has '{GRADES_KEY}'; 01e not drawn")
        return []
    data.sort(key=lambda d: (d[1], d[0]), reverse=False)
    bands = [(s, lo - 0.5, hi - 0.5) for s, lo, hi in criterion_bands(GRADES_CRITERION)]
    xmax = max(n for _, n in data) + 1.2
    k = len(data)

    fig, ax = plt.subplots(figsize=(10, 0.36 * k + 2.0), dpi=200)
    for score, lo, hi in bands:
        lo_c, hi_c = (0 if lo == bands[0][1] else max(lo, 0)), min(hi, xmax)  # lowest band from 0
        ax.axvspan(lo_c, hi_c, color=BAND_COLOURS.get(score, "#eeeeee"), alpha=BAND_ALPHA, lw=0, zorder=0)
        cnt = sum(lo <= n < hi for _, n in data)
        ax.text((lo_c + hi_c) / 2, k - 0.1, f"score {score}", ha="center", va="bottom", fontsize=9,
                color="#333333", fontweight="bold")
        ax.text((lo_c + hi_c) / 2, k + 0.7, f"{cnt} matri{'x' if cnt == 1 else 'ces'}", ha="center",
                va="bottom", fontsize=8, color="#555555")
        if lo > 0 and lo != bands[0][1]:
            ax.axvline(lo, color="#ffffff", lw=1.5, zorder=0.5)
    for i, (poly, n) in enumerate(data):
        ax.barh(i, n, color=vp.INK, height=0.62, zorder=2)
        ax.text(n + xmax * 0.008, i, str(n), va="center", fontsize=8.5, color="#333333", zorder=3)
    ax.set_yticks(range(k)); ax.set_yticklabels([p for p, _ in data], fontsize=9)
    ax.set_xlim(0, xmax); ax.set_ylim(-0.6, k + 1.5)
    ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
    ax.set_xlabel("Amount of soft magnetic grades")
    ax.set_title(f"Soft magnetic grades per matrix against the score bands", pad=10)
    ax.tick_params(axis="y", length=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    outs = vp.save_matplotlib(fig, OUT_DIR, name)
    plt.close(fig)

    gfig = go.Figure(go.Bar(y=[p for p, _ in data], x=[n for _, n in data], orientation="h",
                            marker_color=vp.INK, hovertemplate="<b>%{y}</b><br>%{x} grades<extra></extra>"))
    for score, lo, hi in bands:
        gfig.add_vrect(x0=0 if lo == bands[0][1] else max(lo, 0), x1=min(hi, xmax), fillcolor=BAND_COLOURS.get(score, "#eeeeee"),
                       opacity=BAND_ALPHA, line_width=0, layer="below", annotation_text=f"score {score}",
                       annotation_position="top")
    gfig.update_layout(title="Soft magnetic grades per matrix against the score bands", template="plotly_white",
                       height=30 * k + 200, xaxis=dict(title="Soft magnetic grades", range=[0, xmax], dtick=1))
    outs.append(vp.save_plotly_html(gfig, OUT_DIR, name))
    return outs


# ---------- 01f, 01g: table of the compounds of one matrix, sorted by permeability ----------
# (matrix, output name); one table per entry.
TABLES = [("PA12", "01f_pa12_compounds_table"), ("PA6", "01g_pa6_compounds_table")]
# (column header, note property, width in inches). Text wraps to the width, so the table stays narrow
# enough for half a slide. "Grade" falls back to the note name. A property listed in KNOWN_COLUMNS is
# shown as Yes / No (whether the note has a value), not as the value.
TABLE_COLUMNS = [("Manufacturer", "Manufacturer", 1.1), ("Name", "Grade", 1.25),
                 ("Permeability", "Permeability", 1.0), ("Saturation (T)", "Magnetic saturation (T)", 0.85),
                 ("Geometry known", "Permeability geometry", 0.8), ("Price (DKK/kg)", "Price (DKK/kg)", 0.85),
                 ("Status", "Status", 1.0)]
KNOWN_COLUMNS = {"Permeability geometry"}   # the test geometry of the permeability value
TABLE_TITLE = "Overview of the {matrix} soft magnetic compounds"


def table_rows(matrix):
    """Soft magnetic compounds (same notes as 01a) with this matrix, highest permeability first
    (upper end of a range, the value the criterion scores); compounds without permeability last."""
    keep, _ = vp.load_base_filter(BASE_FILE)
    out = []
    for path, rel in vp.vault_notes():
        fm = frontmatter(path)
        if not fm or not keep(fm, rel) or normalise_matrix(fm.get(MATRIX_KEY)) != matrix:
            continue
        cells = {}
        for _, prop, _ in TABLE_COLUMNS:
            v = fm.get(prop)
            if isinstance(v, list):
                v = ", ".join(str(x) for x in v)
            v = "" if v in (None, "") else str(v).replace("[[", "").replace("]]", "").strip('"')
            known = bool(v) and v.strip().lower() != "n/a"
            cells[prop] = ("Yes" if known else "No") if prop in KNOWN_COLUMNS else (v.strip() if known else "–")
        if cells["Grade"] == "–":
            cells["Grade"] = path.stem
        mu_raw = fm.get(MU_KEY)
        mu = parse_upper(mu_raw) if parse_upper(mu_raw) is not None else parse_value(mu_raw)
        ordered = str(fm.get(STATUS_KEY) or "").strip().lower().startswith(ORDERED_STATUS)
        out.append((mu, cells, ordered))
    out.sort(key=lambda r: (r[0] is None, -(r[0] or 0)))
    return out


def plot_table(matrix, name):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import plotly.graph_objects as go

    rows = table_rows(matrix)
    if not rows:
        vp.warnings.append(f"no soft magnetic compounds with matrix {matrix}; table {name} not drawn")
        return []
    import textwrap
    SIZE, HEAD_SIZE, LINE, PAD, MX, TOP = 8.5, 8.5, 0.165, 0.11, 0.2, 0.7

    def wrap(text, w, size):  # wrap to the column width (rough: 0.56 em per character)
        n = max(4, int((w - 0.16) * 72 / (size * 0.56)))
        return textwrap.fill(text, n, break_long_words=False)

    heads = [wrap(h, w, HEAD_SIZE) for h, _, w in TABLE_COLUMNS]
    head_h = max(h.count("\n") + 1 for h in heads) * LINE + 2 * PAD
    cell_text = [[wrap(cells[prop], w, SIZE) for _, prop, w in TABLE_COLUMNS] for _, cells, _ in rows]
    row_h = [max(c.count("\n") + 1 for c in r) * LINE + 2 * PAD for r in cell_text]
    width = sum(w for *_, w in TABLE_COLUMNS) + 2 * MX
    height = TOP + head_h + sum(row_h) + 0.45
    fig = plt.figure(figsize=(width, height), dpi=220)
    fig.patch.set_facecolor("#fcfcfb")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width); ax.set_ylim(height, 0); ax.axis("off")

    x, y = MX, TOP
    ax.add_patch(plt.Rectangle((MX, y), width - 2 * MX, head_h, facecolor=vp.INK, edgecolor="none"))
    for head, (_, _, w) in zip(heads, TABLE_COLUMNS):
        ax.text(x + 0.08, y + head_h / 2, head, ha="left", va="center", fontsize=HEAD_SIZE, fontweight="bold",
                color="#ffffff", linespacing=1.15)
        x += w
    y += head_h
    for k, ((_, _, ordered), texts, h) in enumerate(zip(rows, cell_text, row_h)):
        if k % 2:
            ax.add_patch(plt.Rectangle((MX, y), width - 2 * MX, h, facecolor="#f1f0ec", edgecolor="none"))
        x = MX
        for txt, (_, _, w) in zip(texts, TABLE_COLUMNS):
            ax.text(x + 0.08, y + h / 2, txt, ha="left", va="center", fontsize=SIZE, color=vp.INK,
                    fontweight="bold" if ordered else "normal", linespacing=1.15)
            x += w
        y += h
    ax.plot([MX, width - MX], [y, y], color="#d9d8d2", lw=1)
    ax.text(width / 2, 0.36, TABLE_TITLE.format(matrix=matrix), ha="center", va="center", fontsize=12.5,
            color=vp.INK)
    ax.text(MX, y + 0.24, "Sorted by permeability (upper end of a range).\nOrdered compounds in bold.",
            ha="left", va="center", fontsize=7.5, color="#898781", linespacing=1.2)
    outs = vp.save_matplotlib(fig, OUT_DIR, name, formats=("png", "svg"), facecolor="#fcfcfb")
    plt.close(fig)

    columns = [[cells[prop] for _, cells, _ in rows] for _, prop, _ in TABLE_COLUMNS]
    weight = [["bold" if o else "normal" for *_, o in rows]] * len(TABLE_COLUMNS)
    gfig = go.Figure(go.Table(
        columnwidth=[w for *_, w in TABLE_COLUMNS],
        header=dict(values=[f"<b>{h}</b>" for h, *_ in TABLE_COLUMNS], fill_color=vp.INK,
                    font=dict(color="white"), align="left"),
        cells=dict(values=[[f"<b>{v}</b>" if o else v for v, (*_, o) in zip(col, rows)] for col in columns],
                   fill_color=[["#ffffff" if k % 2 == 0 else "#f1f0ec" for k in range(len(rows))]],
                   align="left")))
    gfig.update_layout(title=TABLE_TITLE.format(matrix=matrix) + " (sorted by permeability, ordered in bold)",
                       height=32 * len(rows) + 160, margin=dict(l=20, r=20, t=60, b=20))
    outs.append(vp.save_plotly_html(gfig, OUT_DIR, name))
    return outs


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
    outputs += plot_mu_bars(plain, top, NAME_MU_BARS)
    outputs += plot_grade_bars(NAME_GRADE_BARS)
    for matrix, tname in TABLES:
        outputs += plot_table(matrix, tname)

    print(f"Plotted: {len(rows)}  ({sum(r['filled'] for r in rows)} with one value missing -> 0, "
          f"{sum(len(ends(r)) == 2 for r in rows)} ranges)")
    print(f"Skipped (both values missing): {len(skipped)}  {', '.join(sorted(skipped))}")
    print(f"Matrices found: {', '.join(sorted({r['matrix'] for r in rows}))}")
    print(f"Top {len(top)} matrices (frequency in the top {n_top} by permeability): "
          + ", ".join(f"{m} ({counts.get(m, 0)})" for m in top))
    print("Wrote: " + "\n       ".join(vp.rel(p) for p in outputs))


if __name__ == "__main__":
    main()
